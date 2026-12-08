{# TypeScript service shares the Node gitignore body. #}
{% include "_shared/node_gitignore.tpl" %}
{% if database == "sqlite" %}
/data/
*.sqlite3
*.sqlite3-*
{% endif %}
