{% if include_redis_cache %}
pub mod cache;
{% endif %}
{% if include_sqlite_database or include_mysql_database %}
pub mod database;
{% endif %}
