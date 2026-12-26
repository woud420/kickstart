// Copied into a generated Rust MySQL service as src/clients/database/contract.rs
// by tests/integration/services/test_rust_mysql.py, which runs it against a real server.
use super::*;
use sqlx::{AssertSqlSafe, MySqlPool, Row};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

type ProbeResult = Result<(), Box<dyn error::Error>>;

const MIGRATION: &str = include_str!("../../../migrations/001_initial.sql");
const PASSWORD: &str = "p@ss:w/rd %?#";
const FOUR_BYTE: &str = "committed naïve ✓ 🐬";

fn tls() -> Result<DatabaseTls, Box<dyn error::Error>> {
    Ok(match env::var_os("KICKSTART_TEST_MYSQL_CA_FILE") {
        Some(path) => DatabaseTls::VerifyCa(std::fs::read(path)?),
        None => DatabaseTls::Disabled,
    })
}

fn encode(value: &str) -> String {
    percent_encoding::utf8_percent_encode(value, percent_encoding::NON_ALPHANUMERIC).to_string()
}

async fn count(pool: &MySqlPool, name: &str) -> Result<i64, sqlx::Error> {
    sqlx::query_scalar("SELECT COUNT(*) FROM example_items WHERE name = ?")
        .bind(name)
        .fetch_one(pool)
        .await
}

async fn run(pool: &MySqlPool, sql: String) -> Result<(), sqlx::Error> {
    sqlx::raw_sql(AssertSqlSafe(sql)).execute(pool).await.map(drop)
}

async fn settle(pool: &MySqlPool) -> ProbeResult {
    for _ in 0..200 {
        if pool.num_idle() == pool.size() as usize {
            return Ok(());
        }
        actix_web::rt::time::sleep(Duration::from_millis(10)).await;
    }
    Err("released connections did not return to the pool".into())
}

#[derive(Debug)]
struct Rejected;

impl fmt::Display for Rejected {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        formatter.write_str("rejected by the probe")
    }
}

impl From<sqlx::Error> for Rejected {
    fn from(_: sqlx::Error) -> Self {
        Self
    }
}

#[actix_web::test]
async fn generated_client_works_against_mysql() -> ProbeResult {
    let admin_url = env::var("KICKSTART_TEST_MYSQL_DSN")?;
    let admin = create_pool(&admin_url, tls()?)?;
    let version = health_check(&admin).await?;
    let mariadb = version.contains("MariaDB");
    let admin_options = connection_options(&admin_url)?;
    let suffix = SystemTime::now().duration_since(UNIX_EPOCH)?.as_nanos();
    let database = format!("kickstart_rust_{suffix}");
    let user = format!("ks_rust_{}", suffix % 1_000_000_000);

    run(&admin, format!("CREATE DATABASE `{database}` CHARACTER SET utf8mb4")).await?;
    let identified = if mariadb { "" } else { "WITH caching_sha2_password " };
    run(&admin, format!(
        "CREATE USER '{user}'@'%' IDENTIFIED {identified}BY '{PASSWORD}'"
    )).await?;
    run(&admin, format!("GRANT ALL ON `{database}`.* TO '{user}'@'%'")).await?;
    if !mariadb {
        let plugin: String =
            sqlx::query_scalar("SELECT plugin FROM mysql.user WHERE user = ?")
                .bind(&user)
                .fetch_one(&admin)
                .await?;
        assert_eq!(plugin, "caching_sha2_password");
    }

    let url = format!(
        "mysql://{user}:{}@{}:{}/{database}",
        encode(PASSWORD),
        admin_options.host,
        admin_options.port
    );
    assert_eq!(connection_options(&url)?.password(), PASSWORD);

    if !mariadb {
        let plain = create_pool(&url, DatabaseTls::Disabled)?;
        let refused = health_check(&plain).await.expect_err("an unencrypted first login");
        assert!(refused.to_string().contains("RSA"), "{refused}");
        close_pool(&plain).await;
    }

    let pool = create_pool(&url, tls()?)?;
    assert_eq!(pool.size(), 0);
    assert!(!health_check(&pool).await?.is_empty());

    for _ in 0..2 {
        sqlx::raw_sql(MIGRATION).execute(&pool).await?;
    }
    let table = sqlx::query(
        "SELECT ENGINE, TABLE_COLLATION FROM information_schema.TABLES \
         WHERE TABLE_SCHEMA = ? AND TABLE_NAME = 'example_items'",
    )
    .bind(&database)
    .fetch_one(&pool)
    .await?;
    assert_eq!(table.try_get::<String, _>(0)?, "InnoDB");
    assert!(table.try_get::<String, _>(1)?.starts_with("utf8mb4"));

    sqlx::query("INSERT INTO example_items (name) VALUES (?)")
        .bind("autocommitted")
        .execute(&pool)
        .await?;
    let seen_elsewhere: i64 = sqlx::query_scalar(AssertSqlSafe(format!(
        "SELECT COUNT(*) FROM `{database}`.example_items WHERE name = 'autocommitted'"
    )))
    .fetch_one(&admin)
    .await?;
    assert_eq!(seen_elsewhere, 1);

    settle(&pool).await?;
    let opened = pool.size();
    let mut connection = pool.acquire().await?;
    sqlx::raw_sql("BEGIN; INSERT INTO example_items (name) VALUES ('abandoned raw');")
        .execute(&mut *connection)
        .await?;
    drop(connection);
    settle(&pool).await?;
    let mut abandoned = pool.begin().await?;
    sqlx::query("INSERT INTO example_items (name) VALUES ('abandoned transaction')")
        .execute(&mut *abandoned)
        .await?;
    drop(abandoned);
    settle(&pool).await?;
    let stored = transaction(&pool, async |connection| -> Result<String, sqlx::Error> {
        sqlx::query("INSERT INTO example_items (name) VALUES (?)")
            .bind(FOUR_BYTE)
            .execute(&mut *connection)
            .await?;
        sqlx::query_scalar("SELECT name FROM example_items WHERE name = ?")
            .bind(FOUR_BYTE)
            .fetch_one(&mut *connection)
            .await
    })
    .await?;
    assert_eq!(stored, FOUR_BYTE);
    assert_eq!(pool.size(), opened, "the probe reused one pooled connection");
    assert_eq!(count(&pool, "abandoned raw").await?, 0);
    assert_eq!(count(&pool, "abandoned transaction").await?, 0);
    assert_eq!(count(&pool, FOUR_BYTE).await?, 1);

    let rejected = transaction(&pool, async |connection| -> Result<(), Rejected> {
        sqlx::query("INSERT INTO example_items (name) VALUES ('rolled back')")
            .execute(&mut *connection)
            .await?;
        Err(Rejected)
    })
    .await;
    assert!(matches!(rejected, Err(Rejected)));
    assert_eq!(count(&pool, "rolled back").await?, 0);

    let null_name = sqlx::query("INSERT INTO example_items (name) VALUES (NULL)")
        .execute(&pool)
        .await;
    assert!(null_name.is_err());
    sqlx::raw_sql(
        "CREATE TABLE item_tags (item_id BIGINT UNSIGNED NOT NULL, \
         FOREIGN KEY (item_id) REFERENCES example_items(id)) ENGINE=InnoDB",
    )
    .execute(&pool)
    .await?;
    let orphan = sqlx::query("INSERT INTO item_tags (item_id) VALUES (999999)")
        .execute(&pool)
        .await;
    assert!(orphan.is_err());

    close_pool(&pool).await;
    assert!(pool.is_closed());
    let sessions: i64 =
        sqlx::query_scalar("SELECT COUNT(*) FROM information_schema.PROCESSLIST WHERE USER = ?")
            .bind(&user)
            .fetch_one(&admin)
            .await?;
    assert_eq!(sessions, 0);

    run(&admin, format!("DROP USER '{user}'@'%'")).await?;
    run(&admin, format!("DROP DATABASE `{database}`")).await?;
    close_pool(&admin).await;
    Ok(())
}
