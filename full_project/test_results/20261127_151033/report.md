# StudyForge Prompt Test Run Report

- **Timestamp**: `20261127_151033`
- **LM Studio URL**: `http://localhost:1234/v1`
- **Model**: `dry-run`
- **Dry Run**: `True`
- **Total Tests**: `4` | **Passed**: `4` | **Errors**: `0`

## Scope Ingestion Summary

| Scope | Files | Pages | Chunks | Ingestion Time (s) |
| :--- | ---: | ---: | ---: | ---: |
| biology | 1 | 1 | 54 | 11.72 |

## Test Results Overview

| ID | Scope | Category | Mode | Prompt | Status | Questions | Latency (s) |
| ---: | :--- | :--- | :--- | :--- | :--- | ---: | ---: |
| 1 | biology | exam_generation | exam | 3 Question exam generation | PASS | 0 | 0.0 |
| 2 | biology | targeted_topic | drill | Gene regulation | PASS | 0 | 0.01 |
| 3 | biology | irrelevant_or_unsupportable | drill | Life expectancy of zebras | PASS | 0 | 0.01 |
| 4 | biology | poorly_phrased | drill | Usefulness of the sun | PASS | 0 | 0.01 |

## Detailed Test Outputs

### Test 1: Exam Generation with just Biology Notes
- **Scope**: `biology` | **Category**: `exam_generation` | **Mode**: `exam`
- **Prompt**: `3 Question exam generation`
- **Status**: `PASS` (0.0s)
- **Available Chunks**: `54`

### Test 2: Targeted topic question generation with biology notes
- **Scope**: `biology` | **Category**: `targeted_topic` | **Mode**: `drill`
- **Prompt**: `Gene regulation`
- **Status**: `PASS` (0.01s)
- **Top Retrieved Sources**: `[{"source": "OriginOfLife.txt", "page": 1, "score": 0.863}, {"source": "OriginOfLife.txt", "page": 1, "score": 0.6646}, {"source": "OriginOfLife.txt", "page": 1, "score": 0.6128}, {"source": "OriginOfLife.txt", "page": 1, "score": 0.5989}]`

### Test 3: Unsupportable question generation with biology notes
- **Scope**: `biology` | **Category**: `irrelevant_or_unsupportable` | **Mode**: `drill`
- **Prompt**: `Life expectancy of zebras`
- **Status**: `PASS` (0.01s)
- **Top Retrieved Sources**: `[{"source": "OriginOfLife.txt", "page": 1, "score": 0.4442}, {"source": "OriginOfLife.txt", "page": 1, "score": 0.3804}, {"source": "OriginOfLife.txt", "page": 1, "score": 0.3379}, {"source": "OriginOfLife.txt", "page": 1, "score": 0.3312}]`

### Test 4: Poorly formated/phrased question with biology notes
- **Scope**: `biology` | **Category**: `poorly_phrased` | **Mode**: `drill`
- **Prompt**: `Usefulness of the sun`
- **Status**: `PASS` (0.01s)
- **Top Retrieved Sources**: `[{"source": "OriginOfLife.txt", "page": 1, "score": 0.4675}, {"source": "OriginOfLife.txt", "page": 1, "score": 0.413}, {"source": "OriginOfLife.txt", "page": 1, "score": 0.4012}, {"source": "OriginOfLife.txt", "page": 1, "score": 0.38}]`
