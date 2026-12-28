#![allow(dead_code)]

use std::{env, error, fmt};

use percent_encoding::percent_decode_str;
use sqlx::Executor;
use sqlx::mysql::{
    MySqlConnectOptions, MySqlConnection, MySqlPool, MySqlPoolOptions, MySqlSslMode,
};
use url::{Host, Url};

pub const DATABASE_URL_VAR: &str = "DATABASE_URL";
pub const DEFAULT_DATABASE_URL: &str = "mysql://app:app@127.0.0.1:3306/app";
pub const DEFAULT_PORT: u16 = 3306;

#[derive(Debug)]
pub enum DatabaseError {
    InvalidUrl,
    Mysql(sqlx::Error),
}

impl fmt::Display for DatabaseError {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::InvalidUrl => {
                formatter.write_str("expected a URL like mysql://user:password@host:3306/database")
            }
            Self::Mysql(error) => write!(formatter, "mysql error: {error}"),
        }
    }
}

impl error::Error for DatabaseError {
    fn source(&self) -> Option<&(dyn error::Error + 'static)> {
        match self {
            Self::InvalidUrl => None,
            Self::Mysql(error) => Some(error),
        }
    }
}

impl From<sqlx::Error> for DatabaseError {
    fn from(error: sqlx::Error) -> Self {
        Self::Mysql(error)
    }
}

#[derive(Clone, PartialEq, Eq)]
pub struct ConnectionOptions {
    pub host: String,
    pub port: u16,
    pub user: String,
    password: String,
    pub database: String,
}

impl ConnectionOptions {
    pub fn password(&self) -> &str {
        &self.password
    }
}

impl fmt::Debug for ConnectionOptions {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        formatter
            .debug_struct("ConnectionOptions")
            .field("host", &self.host)
            .field("port", &self.port)
            .field("user", &self.user)
            .field("database", &self.database)
            .finish_non_exhaustive()
    }
}

/// How the pool reaches the server. The CA certificates are PEM bytes.
#[derive(Clone, Default)]
pub enum DatabaseTls {
    /// Unencrypted. A login that needs the server's RSA key is refused.
    #[default]
    Disabled,
    /// TLS with the server certificate checked against the CA, but not its host name.
    VerifyCa(Vec<u8>),
    /// TLS with the server certificate checked against the CA and the host name.
    VerifyIdentity(Vec<u8>),
}

pub fn database_url() -> String {
    database_url_from(env::var(DATABASE_URL_VAR).ok())
}

fn database_url_from(value: Option<String>) -> String {
    value
        .filter(|url| !url.is_empty())
        .unwrap_or_else(|| DEFAULT_DATABASE_URL.to_owned())
}

pub fn connection_options(url: &str) -> Result<ConnectionOptions, DatabaseError> {
    let url = Url::parse(url).map_err(|_| DatabaseError::InvalidUrl)?;
    let host = match url.host() {
        Some(Host::Domain(domain)) if !domain.is_empty() => domain.to_owned(),
        Some(Host::Ipv4(address)) => address.to_string(),
        Some(Host::Ipv6(address)) => address.to_string(),
        _ => return Err(DatabaseError::InvalidUrl),
    };
    let database = decode(url.path().strip_prefix('/').unwrap_or_default())?;
    if url.scheme() != "mysql" || database.is_empty() || database.contains('/') {
        return Err(DatabaseError::InvalidUrl);
    }
    Ok(ConnectionOptions {
        host,
        port: url.port().unwrap_or(DEFAULT_PORT),
        user: decode(url.username())?,
        password: decode(url.password().unwrap_or_default())?,
        database,
    })
}

fn decode(value: &str) -> Result<String, DatabaseError> {
    percent_decode_str(value)
        .decode_utf8()
        .map(String::from)
        .map_err(|_| DatabaseError::InvalidUrl)
}

fn mysql_options(options: &ConnectionOptions, tls: DatabaseTls) -> MySqlConnectOptions {
    let mysql = MySqlConnectOptions::new()
        .host(&options.host)
        .port(options.port)
        .username(&options.user)
        .password(&options.password)
        .database(&options.database)
        .charset("utf8mb4");
    match tls {
        DatabaseTls::Disabled => mysql.ssl_mode(MySqlSslMode::Disabled),
        DatabaseTls::VerifyCa(ca) => mysql.ssl_mode(MySqlSslMode::VerifyCa).ssl_ca_from_pem(ca),
        DatabaseTls::VerifyIdentity(ca) => mysql
            .ssl_mode(MySqlSslMode::VerifyIdentity)
            .ssl_ca_from_pem(ca),
    }
}

/// Creates a pool that opens connections on first use. Call it inside the Actix runtime.
pub fn create_pool(url: &str, tls: DatabaseTls) -> Result<MySqlPool, DatabaseError> {
    let options = mysql_options(&connection_options(url)?, tls);
    Ok(MySqlPoolOptions::new()
        .after_release(|connection, _| {
            Box::pin(async move {
                connection.execute("ROLLBACK").await?;
                Ok(true)
            })
        })
        .connect_lazy_with(options))
}

pub async fn transaction<T, E>(
    pool: &MySqlPool,
    work: impl AsyncFnOnce(&mut MySqlConnection) -> Result<T, E>,
) -> Result<T, E>
where
    E: From<sqlx::Error>,
{
    let mut transaction = pool.begin().await?;
    match work(&mut transaction).await {
        Ok(value) => {
            transaction.commit().await?;
            Ok(value)
        }
        Err(error) => {
            // A failed rollback is retried when the pool takes the connection back.
            let _ = transaction.rollback().await;
            Err(error)
        }
    }
}

pub async fn health_check(pool: &MySqlPool) -> Result<String, DatabaseError> {
    Ok(sqlx::query_scalar("SELECT VERSION()")
        .fetch_one(pool)
        .await?)
}

pub async fn close_pool(pool: &MySqlPool) {
    pool.close().await;
}

#[cfg(test)]
mod tests;
