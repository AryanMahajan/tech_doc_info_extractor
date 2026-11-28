# Evaluation Report

Documents evaluated: **7**  
Macro-F1 over the five main types (technologies, versions, dependencies, errors (partial), configurations): **0.768**

## Overall (micro-averaged)

| Type | Precision | Recall | F1 | TP | FP | FN |
|------|----------:|-------:|---:|---:|---:|---:|
| Technologies | 0.952 | 0.779 | 0.857 | 60 | 3 | 17 |
| Versions | 1.000 | 0.873 | 0.932 | 48 | 0 | 7 |
| Dependencies (labelled) | 0.500 | 0.204 | 0.290 | 10 | 10 | 39 |
| Dependencies (unlabelled) | 0.611 | 0.229 | 0.333 | 11 | 7 | 37 |
| Errors (exact) | 1.000 | 0.833 | 0.909 | 15 | 0 | 3 |
| Errors (partial) | 1.000 | 0.833 | 0.909 | 15 | 0 | 3 |
| Configurations | 0.941 | 0.780 | 0.853 | 32 | 2 | 9 |

Configuration value accuracy (on correctly identified items with a gold value): **0.833** (10/12)

## F1 per document

| Document | Tech | Versions | Deps | Errors (partial) | Config |
|----------|-----:|---------:|-----:|-----------------:|-------:|
| edge_device_manual | 0.75 | 0.83 | 0.55 | 1.00 | 0.80 |
| etl_pipeline_design | 0.71 | 0.91 | 0.00 | 1.00 | 1.00 |
| logpipe_operations_guide | 0.87 | 1.00 | 0.46 | 0.80 | 0.80 |
| mobile_build_notes | 0.78 | 0.82 | 0.00 | 1.00 | 0.86 |
| notebook_service_readme | 0.92 | 1.00 | 0.00 | 0.80 | 0.80 |
| orderhub_release_notes | 0.94 | 0.94 | 0.55 | 0.67 | 0.73 |
| troubleshooting_faq | 1.00 | 1.00 | 0.25 | 1.00 | 1.00 |

## Subsets

| Subset | Tech | Versions | Deps | Errors (partial) | Config | Macro-F1 |
|--------|-----:|---------:|-----:|-----------------:|-------:|---------:|
| batch1 | 0.86 | 0.94 | 0.23 | 0.88 | 0.81 | 0.744 |
| batch2 | 0.85 | 0.93 | 0.33 | 0.94 | 0.88 | 0.786 |

## Error analysis

### edge_device_manual
- **Technologies**: missed 4: `c`, `edgesensecli`, `mqtt`, `raspberrypi`; spurious 0
- **Versions**: missed 2: `('edgesense', '4.1.2')`, `('raspberrypi', '4')`; spurious 0
- **Dependencies**: missed 4: `('edgesense', 'RUNS_ON', 'raspberrypi')`, `('edgesense', 'USES', 'mqtt')`, `('edgesense', 'WRITTEN_IN', 'c')`, `('edgesensecli', 'REQUIRES', 'python')`; spurious 1: `('edgesense', 'REQUIRES', 'python')`
- **Configurations**: missed 2: `('command', 'edgesenseregisternamelab01')`, `('config_file', 'etcedgesenseconfigtoml')`; spurious 0
- **Config value** `sample_rate`: gold `50`, predicted `['']`

### etl_pipeline_design
- **Technologies**: missed 4: `amazons3`, `dbt`, `snowflake`, `streamline`; spurious 1: `etl`
- **Versions**: missed 1: `('dbt', '1.7')`; spurious 0
- **Dependencies**: missed 9: `('dbt', 'REQUIRES', 'python')`, `('streamline', 'USES', 'airflow')`, `('streamline', 'USES', 'amazons3')`, `('streamline', 'USES', 'apachespark')`, `('streamline', 'USES', 'dbt')`, `('streamline', 'USES', 'greatexpectations')`, `('streamline', 'USES', 'postgresql')`, `('streamline', 'USES', 'snowflake')`, `('streamline', 'WRITTEN_IN', 'python')`; spurious 4: `('etl', 'REQUIRES', 'python')`, `('etl', 'USES', 'greatexpectations')`, `('etl', 'USES', 'postgresql')`, `('etl', 'WRITTEN_IN', 'python')`

### logpipe_operations_guide
- **Technologies**: missed 2: `logrotate`, `systemctl`; spurious 1: `permissiondenied`
- **Dependencies**: missed 7: `('logpipe', 'RUNS_ON', 'centos')`, `('logpipe', 'RUNS_ON', 'debian')`, `('logpipe', 'RUNS_ON', 'kubernetes')`, `('logpipe', 'USES', 'apachekafka')`, `('logpipe', 'USES', 'docker')`, `('logpipe', 'USES', 'elasticsearch')`, `('logpipe', 'USES', 'logrotate')`; spurious 0
- **Errors**: missed 1: `PermissionDenied`; spurious 0
- **Configurations**: missed 2: `('command', 'systemctlstartlogpipe')`, `('config_file', 'etclogpipelogpipeyaml')`; spurious 0
- **Config value** `batch_size`: gold `500`, predicted `['']`

### mobile_build_notes
- **Technologies**: missed 5: `apolloserver`, `graphql`, `jdk`, `sentry`, `xcode`; spurious 0
- **Versions**: missed 3: `('apolloserver', '4')`, `('jdk', '17')`, `('xcode', '15')`; spurious 0
- **Dependencies**: missed 0; spurious 2: `('android', 'REQUIRES', 'retrofit')`, `('android', 'REQUIRES', 'room')`
- **Configurations**: missed 1: `('env_var', 'androidkeystorepath')`; spurious 0

### notebook_service_readme
- **Technologies**: missed 1: `notebookservice`; spurious 1: `notebook`
- **Dependencies**: missed 10: `('notebookservice', 'REQUIRES', 'nodejs')`, `('notebookservice', 'REQUIRES', 'python')`, `('notebookservice', 'REQUIRES', 'redis')`, `('notebookservice', 'USES', 'flask')`, `('notebookservice', 'USES', 'jupyter')`, `('notebookservice', 'USES', 'mysql')`, `('notebookservice', 'USES', 'sqlalchemy')`, `('notebookservice', 'USES', 'sqlite')`, `('notebookservice', 'USES', 'vite')`, `('notebookservice', 'USES', 'vuejs')`; spurious 1: `('notebook', 'USES', 'vuejs')`
- **Errors**: missed 1: `413 Request Entity Too Large`; spurious 0
- **Configurations**: missed 1: `('command', 'flaskdbupgrade')`; spurious 2: `('parameter', 'configexampleini')`, `('parameter', 'kernelid')`

### orderhub_release_notes
- **Technologies**: missed 1: `maven`; spurious 0
- **Versions**: missed 1: `('orderhub', '5.1.3')`; spurious 0
- **Dependencies**: missed 4: `('orderhub', 'INCOMPATIBLE_WITH', 'java')`, `('orderhub', 'USES', 'apachekafka')`, `('orderhub', 'USES', 'postgresql')`, `('orderhub', 'USES', 'springboot')`; spurious 1: `('orderhub', 'COMPATIBLE_WITH', 'java')`
- **Errors**: missed 1: `HTTP 503 Service Unavailable`; spurious 0
- **Configurations**: missed 3: `('command', 'javajarorderhubjar')`, `('parameter', 'orderhubcacheexpiry')`, `('parameter', 'orderhubcachettl')`; spurious 0

### troubleshooting_faq
- **Dependencies**: missed 5: `('analyticsworkbench', 'REQUIRES', 'python')`, `('analyticsworkbench', 'RUNS_ON', 'debian')`, `('analyticsworkbench', 'USES', 'duckdb')`, `('analyticsworkbench', 'USES', 'plotly')`, `('analyticsworkbench', 'USES', 'polars')`; spurious 1: `('analyticsworkbench', 'USES', 'debian')`
