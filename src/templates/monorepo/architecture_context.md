# Architecture Context

```mermaid
flowchart LR
  UI["apps/: UI or edge app"] -->|HTTP| API["services/: service API"]
{% if uses_kubernetes %}
  API -->|container| K8s[Kubernetes]
  K8s -->|provisions| Providers[{{ cloud_label }}]
{% endif %}
{% if uses_cloudflare_workers %}
  UI -->|edge route| Worker[Cloudflare Worker]
  Worker -->|calls| API
{% endif %}
{% if local_only %}
  API -->|container| Compose[Docker Compose]
{% elif not uses_kubernetes %}
  API -->|provider resources| Providers[{{ cloud_label }}]
{% endif %}

  classDef ui fill:#E0F7FA,stroke:#00ACC1,color:#006064;
  classDef service fill:#E8F5E9,stroke:#43A047,color:#1B5E20;
  classDef infra fill:#ECEFF1,stroke:#607D8B,color:#263238;

  class UI ui;
  class API{% if uses_cloudflare_workers %},Worker{% endif %} service;
  class {% if local_only %}Compose{% else %}{% if uses_kubernetes %}K8s,{% endif %}Providers{% endif %} infra;
```

`apps/` and `services/` hold the contained projects; the system generates none
itself. Add databases, caches, queues, object stores and external APIs to this
diagram when a contained project starts using them.
