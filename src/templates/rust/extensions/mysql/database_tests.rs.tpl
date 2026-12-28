use super::*;

type TestResult = Result<(), Box<dyn error::Error>>;

const CA: &[u8] = b"-----BEGIN CERTIFICATE-----\n";

#[test]
fn connection_options_decode_the_url() -> TestResult {
    let options = connection_options("mysql://us%40er:p%40ss%3Aw%2Frd@db.internal:3307/orders")?;

    assert_eq!(options.host, "db.internal");
    assert_eq!(options.port, 3307);
    assert_eq!(options.user, "us@er");
    assert_eq!(options.password(), "p@ss:w/rd");
    assert_eq!(options.database, "orders");
    Ok(())
}

#[test]
fn connection_options_default_the_port_and_accept_ipv6_hosts() -> TestResult {
    let options = connection_options("mysql://app:app@[::1]/app")?;

    assert_eq!(options.host, "::1");
    assert_eq!(options.port, DEFAULT_PORT);
    Ok(())
}

#[test]
fn invalid_urls_are_rejected_without_echoing_them() {
    for url in [
        "postgres://app:secret@127.0.0.1/app",
        "mysql://app:secret@127.0.0.1",
        "mysql://app:secret@127.0.0.1/",
        "mysql://app:secret@/app",
        "mysql://app:secret%FF@127.0.0.1/app",
        "not a url secret",
    ] {
        let error = connection_options(url).expect_err(url);
        assert!(matches!(error, DatabaseError::InvalidUrl), "{url}");
        assert!(!error.to_string().contains("secret"), "{url}");
    }
}

#[test]
fn debug_output_leaves_the_password_out() -> TestResult {
    let options = connection_options("mysql://app:hunter2@127.0.0.1/app")?;

    let printed = format!("{options:?}");
    assert!(printed.contains("127.0.0.1") && !printed.contains("hunter2"));
    Ok(())
}

#[test]
fn database_url_is_read_without_connecting() {
    let configured = "mysql://reader:pw@db.internal/reports".to_owned();

    assert_eq!(database_url_from(Some(configured.clone())), configured);
    assert_eq!(database_url_from(Some(String::new())), DEFAULT_DATABASE_URL);
    assert_eq!(database_url_from(None), DEFAULT_DATABASE_URL);
}

#[test]
fn driver_options_use_utf8mb4_and_never_negotiate_unverified_tls() -> TestResult {
    let options = connection_options(DEFAULT_DATABASE_URL)?;
    let modes = [
        (DatabaseTls::Disabled, "Disabled"),
        (DatabaseTls::VerifyCa(CA.to_vec()), "VerifyCa"),
        (DatabaseTls::VerifyIdentity(CA.to_vec()), "VerifyIdentity"),
    ];

    for (tls, expected) in modes {
        let mysql = mysql_options(&options, tls);
        assert_eq!(mysql.get_charset(), "utf8mb4");
        assert_eq!(mysql.get_host(), "127.0.0.1");
        assert_eq!(mysql.get_port(), DEFAULT_PORT);
        assert_eq!(mysql.get_username(), "app");
        assert_eq!(mysql.get_database(), Some("app"));
        assert_eq!(format!("{:?}", mysql.get_ssl_mode()), expected);
    }
    Ok(())
}

#[actix_web::test]
async fn the_pool_connects_on_first_use_and_closes() -> TestResult {
    let pool = create_pool("mysql://app:app@127.0.0.1:1/app", DatabaseTls::Disabled)?;
    assert_eq!(pool.size(), 0);

    close_pool(&pool).await;
    assert!(pool.is_closed());
    Ok(())
}

#[actix_web::test]
async fn an_invalid_url_creates_no_pool() {
    assert!(matches!(
        create_pool("mysql://app:secret@127.0.0.1", DatabaseTls::Disabled),
        Err(DatabaseError::InvalidUrl)
    ));
}

#[actix_web::test]
async fn a_closed_pool_fails_without_running_work() -> TestResult {
    let pool = create_pool(DEFAULT_DATABASE_URL, DatabaseTls::Disabled)?;
    close_pool(&pool).await;

    let mut ran = false;
    let result = transaction(&pool, async |_| -> Result<(), DatabaseError> {
        ran = true;
        Ok(())
    })
    .await;
    assert!(matches!(
        result,
        Err(DatabaseError::Mysql(sqlx::Error::PoolClosed))
    ));
    assert!(!ran);
    assert!(matches!(
        health_check(&pool).await,
        Err(DatabaseError::Mysql(sqlx::Error::PoolClosed))
    ));
    Ok(())
}
