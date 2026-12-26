target/
{% if database == "sqlite" %}

.env
/data/
*.sqlite3
*.sqlite3-*
{% elif database == "mysql" %}

.env
{% endif %}
