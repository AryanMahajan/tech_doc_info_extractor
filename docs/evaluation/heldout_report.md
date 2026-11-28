# Evaluation Report

Documents evaluated: **3**  
Macro-F1 over the five main types (technologies, versions, dependencies, errors (partial), configurations): **0.744**

## Overall (micro-averaged)

| Type | Precision | Recall | F1 | TP | FP | FN |
|------|----------:|-------:|---:|---:|---:|---:|
| Technologies | 0.939 | 0.795 | 0.861 | 31 | 2 | 8 |
| Versions | 1.000 | 0.885 | 0.939 | 23 | 0 | 3 |
| Dependencies (labelled) | 0.500 | 0.150 | 0.231 | 3 | 3 | 17 |
| Dependencies (unlabelled) | 0.500 | 0.150 | 0.231 | 3 | 3 | 17 |
| Errors (exact) | 1.000 | 0.778 | 0.875 | 7 | 0 | 2 |
| Errors (partial) | 1.000 | 0.778 | 0.875 | 7 | 0 | 2 |
| Configurations | 0.867 | 0.765 | 0.812 | 13 | 2 | 4 |

Configuration value accuracy (on correctly identified items with a gold value): **0.800** (4/5)

## F1 per document

| Document | Tech | Versions | Deps | Errors (partial) | Config |
|----------|-----:|---------:|-----:|-----------------:|-------:|
| logpipe_operations_guide | 0.87 | 1.00 | 0.46 | 0.80 | 0.80 |
| mobile_build_notes | 0.78 | 0.82 | 0.00 | 1.00 | 0.86 |
| notebook_service_readme | 0.92 | 1.00 | 0.00 | 0.80 | 0.80 |

## Error analysis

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
