# Evaluation Report

Documents evaluated: **6**  
Macro-F1 over the five main types (technologies, versions, dependencies, errors (partial), configurations): **0.970**

## Overall (micro-averaged)

| Type | Precision | Recall | F1 | TP | FP | FN |
|------|----------:|-------:|---:|---:|---:|---:|
| Technologies | 0.980 | 1.000 | 0.990 | 97 | 2 | 0 |
| Versions | 1.000 | 1.000 | 1.000 | 82 | 0 | 0 |
| Dependencies (labelled) | 0.981 | 0.797 | 0.879 | 51 | 1 | 13 |
| Dependencies (unlabelled) | 1.000 | 0.820 | 0.901 | 50 | 0 | 11 |
| Errors (exact) | 1.000 | 1.000 | 1.000 | 24 | 0 | 0 |
| Errors (partial) | 1.000 | 1.000 | 1.000 | 24 | 0 | 0 |
| Configurations | 1.000 | 0.961 | 0.980 | 49 | 0 | 2 |

Configuration value accuracy (on correctly identified items with a gold value): **1.000** (24/24)

## F1 per document

| Document | Tech | Versions | Deps | Errors (partial) | Config |
|----------|-----:|---------:|-----:|-----------------:|-------:|
| api_reference_payments | 1.00 | 1.00 | 0.75 | 1.00 | 1.00 |
| incident_report_cluster | 1.00 | 1.00 | 0.80 | 1.00 | 1.00 |
| install_guide_dataflow | 1.00 | 1.00 | 1.00 | 1.00 | 0.97 |
| research_paper_excerpt | 0.93 | 1.00 | 0.67 | 1.00 | 0.92 |
| shopfront_readme | 1.00 | 1.00 | 0.88 | 1.00 | 1.00 |
| software_manual_visionkit | 1.00 | 1.00 | 0.85 | 1.00 | 1.00 |

## Error analysis

### api_reference_payments
- **Dependencies**: missed 4: `('paylink', 'COMPATIBLE_WITH', 'go')`, `('paylink', 'COMPATIBLE_WITH', 'java')`, `('paylink', 'COMPATIBLE_WITH', 'python')`, `('paylink', 'COMPATIBLE_WITH', 'typescript')`; spurious 0

### incident_report_cluster
- **Dependencies**: missed 1: `('apachespark', 'RUNS_ON', 'hadoop')`; spurious 0

### install_guide_dataflow
- **Configurations**: missed 1: `('parameter', 'port')`; spurious 0

### research_paper_excerpt
- **Technologies**: missed 0; spurious 2: `lora`, `starcoder`
- **Dependencies**: missed 1: `('pytorch', 'USES', 'cuda')`; spurious 0
- **Configurations**: missed 1: `('config_file', 'configslorayaml')`; spurious 0

### shopfront_readme
- **Dependencies**: missed 4: `('shopfront', 'REQUIRES', 'nodejs')`, `('shopfront', 'REQUIRES', 'npm')`, `('shopfront', 'USES', 'mongodb')`, `('shopfront', 'USES', 'react')`; spurious 0

### software_manual_visionkit
- **Dependencies**: missed 3: `('visionkit', 'COMPATIBLE_WITH', 'python')`, `('visionkit', 'REQUIRES', 'c++')`, `('visionkit', 'REQUIRES', 'cudnn')`; spurious 1: `('visionkit', 'COMPATIBLE_WITH', 'c++')`
