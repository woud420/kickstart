#![allow(dead_code)]

use std::ffi::OsString;
use std::path::{Path, PathBuf};
use std::{error, fmt, fs, io};

use rusqlite::Connection;

pub const SQLITE_PATH_VAR: &str = "SQLITE_PATH";
pub const DEFAULT_SQLITE_PATH: &str = "data/app.sqlite3";

#[derive(Debug)]
pub enum DatabaseError {
    Io(io::Error),
    Sqlite(rusqlite::Error),
}

impl fmt::Display for DatabaseError {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Io(error) => write!(formatter, "cannot create the database directory: {error}"),
            Self::Sqlite(error) => write!(formatter, "sqlite error: {error}"),
        }
    }
}

impl error::Error for DatabaseError {
    fn source(&self) -> Option<&(dyn error::Error + 'static)> {
        match self {
            Self::Io(error) => Some(error),
            Self::Sqlite(error) => Some(error),
        }
    }
}

impl From<io::Error> for DatabaseError {
    fn from(error: io::Error) -> Self {
        Self::Io(error)
    }
}

impl From<rusqlite::Error> for DatabaseError {
    fn from(error: rusqlite::Error) -> Self {
        Self::Sqlite(error)
    }
}

pub fn sqlite_path() -> PathBuf {
    sqlite_path_from(std::env::var_os(SQLITE_PATH_VAR))
}

fn sqlite_path_from(value: Option<OsString>) -> PathBuf {
    value
        .filter(|path| !path.is_empty())
        .map_or_else(|| PathBuf::from(DEFAULT_SQLITE_PATH), PathBuf::from)
}

pub fn connect_database(path: &Path) -> Result<Connection, DatabaseError> {
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent)?;
    }
    let connection = Connection::open(path)?;
    connection.pragma_update(None, "foreign_keys", true)?;
    Ok(connection)
}

pub fn health_check(connection: &Connection) -> rusqlite::Result<()> {
    connection.query_row("SELECT 1", [], |_| Ok(()))
}

#[cfg(test)]
mod tests;
