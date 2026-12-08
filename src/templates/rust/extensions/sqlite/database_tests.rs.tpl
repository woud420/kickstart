use super::*;
use actix_web::web;
use rusqlite::ErrorCode;
use std::time::Duration;
use tempfile::TempDir;

type TestResult = Result<(), Box<dyn error::Error>>;

const MIGRATION: &str = include_str!("../../../migrations/001_initial.sql");
const INSERT: &str = "INSERT INTO example_items (name) VALUES (?1)";

fn migrated(path: &Path) -> Result<Connection, DatabaseError> {
    let connection = connect_database(path)?;
    connection.execute_batch(MIGRATION)?;
    Ok(connection)
}

fn names(connection: &Connection) -> rusqlite::Result<Vec<String>> {
    let mut statement = connection.prepare("SELECT name FROM example_items ORDER BY id")?;
    statement.query_map([], |row| row.get(0))?.collect()
}

fn error_code<T>(result: rusqlite::Result<T>) -> Option<ErrorCode> {
    result.err().and_then(|error| error.sqlite_error_code())
}

#[test]
fn crud_changes_persist_across_connections() -> TestResult {
    let directory = TempDir::new()?;
    let path = directory.path().join("nested").join("app.sqlite3");
    assert!(!path.exists());

    let connection = migrated(&path)?;
    connection.execute(INSERT, ["draft"])?;
    connection.execute(
        "UPDATE example_items SET name = ?1 WHERE name = ?2",
        ["saved", "draft"],
    )?;
    health_check(&connection)?;
    connection.close().map_err(|(_, error)| error)?;

    let reopened = connect_database(&path)?;
    assert_eq!(names(&reopened)?, ["saved"]);
    reopened.execute("DELETE FROM example_items WHERE name = ?1", ["saved"])?;
    drop(reopened);
    assert!(names(&connect_database(&path)?)?.is_empty());
    Ok(())
}

#[test]
fn transactions_commit_all_or_nothing() -> TestResult {
    let directory = TempDir::new()?;
    let path = directory.path().join("app.sqlite3");
    let mut connection = migrated(&path)?;

    let transaction = connection.transaction()?;
    transaction.execute(INSERT, ["kept"])?;
    transaction.commit()?;

    let transaction = connection.transaction()?;
    transaction.execute(INSERT, ["discarded"])?;
    let failed = transaction.execute("INSERT INTO example_items (name) VALUES (NULL)", []);
    assert_eq!(error_code(failed), Some(ErrorCode::ConstraintViolation));
    drop(transaction);

    assert_eq!(names(&connect_database(&path)?)?, ["kept"]);
    Ok(())
}

#[test]
fn closing_a_connection_rolls_back_and_releases_its_lock() -> TestResult {
    let directory = TempDir::new()?;
    let path = directory.path().join("app.sqlite3");
    let writer = migrated(&path)?;
    writer.execute_batch(
        "BEGIN IMMEDIATE; INSERT INTO example_items (name) VALUES ('unfinished');",
    )?;

    let other = connect_database(&path)?;
    other.busy_timeout(Duration::ZERO)?;
    assert_eq!(
        error_code(other.execute(INSERT, ["blocked"])),
        Some(ErrorCode::DatabaseBusy)
    );

    drop(writer);
    other.execute(INSERT, ["after close"])?;
    assert_eq!(names(&other)?, ["after close"]);
    Ok(())
}

#[test]
fn foreign_keys_are_enforced_on_every_connection() -> TestResult {
    let directory = TempDir::new()?;
    let path = directory.path().join("app.sqlite3");
    for _ in 0..2 {
        let connection = migrated(&path)?;
        connection.execute_batch(
            "CREATE TABLE IF NOT EXISTS item_tags (item_id INTEGER REFERENCES example_items(id));",
        )?;
        let orphan = connection.execute("INSERT INTO item_tags (item_id) VALUES (?1)", [999]);
        assert_eq!(error_code(orphan), Some(ErrorCode::ConstraintViolation));
    }
    Ok(())
}

#[test]
fn invalid_targets_fail_with_typed_errors() -> TestResult {
    let directory = TempDir::new()?;
    let file = directory.path().join("not-a-directory");
    fs::write(&file, "")?;

    assert!(matches!(
        connect_database(directory.path()),
        Err(DatabaseError::Sqlite(_))
    ));
    assert!(matches!(
        connect_database(&file.join("app.sqlite3")),
        Err(DatabaseError::Io(_))
    ));
    Ok(())
}

#[test]
fn sqlite_path_is_configured_without_opening_a_database() -> TestResult {
    let directory = TempDir::new()?;
    let configured = directory.path().join("configured.sqlite3");

    assert_eq!(
        sqlite_path_from(Some(configured.clone().into())),
        configured
    );
    assert_eq!(
        sqlite_path_from(Some(OsString::new())),
        Path::new(DEFAULT_SQLITE_PATH)
    );
    assert_eq!(sqlite_path_from(None), Path::new(DEFAULT_SQLITE_PATH));
    assert!(!configured.exists());
    Ok(())
}

#[actix_web::test]
async fn database_work_runs_on_the_blocking_pool() -> TestResult {
    let directory = TempDir::new()?;
    let path = directory.path().join("app.sqlite3");
    let count = web::block(move || -> Result<i64, DatabaseError> {
        let connection = migrated(&path)?;
        connection.execute(INSERT, ["from a handler"])?;
        Ok(connection.query_row("SELECT COUNT(*) FROM example_items", [], |row| row.get(0))?)
    })
    .await??;
    assert_eq!(count, 1);
    Ok(())
}
