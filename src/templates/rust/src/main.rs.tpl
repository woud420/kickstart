{% if include_redis_cache or include_sqlite_database or include_mysql_database %}mod clients;
{% endif %}{% if include_jwt_auth %}mod handler;
{% endif %}{% if include_redis_cache or include_jwt_auth or include_sqlite_database or include_mysql_database %}
{% endif %}use actix_web::{App, HttpResponse, HttpServer, web};

#[actix_web::main]
async fn main() -> std::io::Result<()> {
    HttpServer::new(|| {
        App::new()
            .route(
                "/",
                web::get().to(|| async { HttpResponse::Ok().json("Hello World") }),
            )
            .route(
                "/healthz",
                web::get().to(|| async { HttpResponse::Ok().finish() }),
            )
    })
    .bind("0.0.0.0:8080")?
    .run()
    .await
}
