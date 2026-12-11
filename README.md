# ER Diagram Constraint Checker (CSCE 411 Final Project)

Given an ER diagram and its database, this tool checks every key, cardinality, participation and foreign-key rule in the diagram against the data. It marks each rule VALID or VIOLATED, shows the rows that prove it, and suggests a fix. We compare two ways of checking: a strict checker (Method A) and a clean-and-tolerant checker (Method B).

Team: Dat, Thang, Nick, Minh (defense team)

## Setup

Python 3.10 or newer.

```bash
pip install -r requirements.txt
```

### Databases

The three SQLite files are not in git. Download them into `data/databases/`:

```bash
curl -L -o data/databases/chinook.db https://github.com/lerocha/chinook-database/releases/download/v1.4.5/Chinook_Sqlite.sqlite
curl -L -o data/databases/northwind.db https://raw.githubusercontent.com/jpwhite3/northwind-SQLite3/4f56e7f5906dfd23b25244c5bfe8fb5da6402efd/dist/northwind.db
curl -L -o data/databases/sakila.db https://raw.githubusercontent.com/bradleygrant/sakila-sqlite3/9394b42d13888c3d3d3d56cd7e9c84fadafb71c7/sakila_master.db
```

| Database | Tables | Rows | Entities | Relationships (1:N / M:N) | Rules |
| --- | --- | --- | --- | --- | --- |
| Chinook | 11 | 15,607 | 10 | 10 (9 / 1) | 35 |
| Northwind | 13 | 625,890 | 10 | 10 (7 / 3) | 31 |
| Sakila | 16 | 46,273 | 14 | 20 (18 / 2) | 70 |

Northwind's `Order Details` alone has 609,283 rows. Two Northwind tables (`CustomerCustomerDemo`, `CustomerDemographics`) and Sakila's `film_text` are empty.

The correct diagrams in `data/diagrams/` come from each database's own schema (`python -m bench.make_diagrams --data data/databases/chinook.db --out data/diagrams/chinook.json`); see that script's docstring for how keys, junction tables and participation are decided. All three are all VALID on their data, and none needed loosening.

### Test cases

```bash
python -m bench.inject_errors --diagram data/diagrams/chinook.json --data data/databases/chinook.db --out data/cases/chinook
python -m bench.inject_errors --diagram data/diagrams/northwind.json --data data/databases/northwind.db --out data/cases/northwind
python -m bench.inject_errors --diagram data/diagrams/sakila.json --data data/databases/sakila.db --out data/cases/sakila
```

With the default seed 0 and `--max-per-target 3` this makes 178 cases (Chinook 45, Northwind 51, Sakila 82). Each folder gets `case_NNNN.json`, `labels.csv` and `meta.json` (which database and correct diagram the cases came from). Dirty copies come from `bench.inject_dirty.dirty_copy(tables, diagram, kind, rate, seed)` with kind `"fixable"` or `"unfixable"`.

## Run

From the repo root:

```bash
python run.py --data data/toy --diagram data/toy/diagram.json
python run.py --data data/toy --diagram data/toy/diagram.json --method B --threshold 0.01
```

| Option | Meaning |
| --- | --- |
| `--data` | SQLite file, or a folder of CSV files (one file per table) |
| `--diagram` | Diagram JSON file ([format](docs/diagram-format.md)) |
| `--method` | `A` strict (default) or `B` clean + tolerant |
| `--threshold` | Method B only: share of rows allowed to break a rule, e.g. `0.01` = 1% |
| `--json PATH` | Also write the report as JSON |
| `--draw PATH` | Also draw the diagram with broken rules in red (PNG) |

Exit code: 0 = every rule valid, 1 = at least one rule violated, 2 = input problem, 3 = a check or Method B cleaning is not implemented yet (result incomplete).

### Booth demo

Four commands on the toy shop in `data/toy/` (4 customers, 4 orders, 4 products, 3 departments, 6 employees). Add `--draw demo.png` to any of them to get the ER diagram with broken rules in red.

```bash
python run.py --data data/toy --diagram data/toy/diagram.json
python run.py --data data/toy --diagram data/toy/wrong_diagram.json
python run.py --data data/toy_dirty --diagram data/toy/diagram.json
python run.py --data data/toy_dirty --diagram data/toy/diagram.json --method B
```

| Step | Input | Expected output |
| --- | --- | --- |
| 1. Correct diagram, clean data | `diagram.json` on `data/toy` | `Score: 17/17 rules valid (100%)`, exit 0 |
| 2. Wrong diagram | `wrong_diagram.json` on `data/toy` | `Score: 16/18 rules valid (89%)`, exit 1. `cardinality:places` is VIOLATED because the diagram says each customer places one order (1:1), but Alice (customer 1) has orders 101 and 102; fix: change it to 1:N. `participation:contains.right` is VIOLATED because the diagram says every product is ordered, but nobody ordered P4 (USB Cable); fix: make it partial. |
| 3. Dirty data, Method A | `diagram.json` on `data/toy_dirty` | `Score: 11/17 rules valid (65%)`, exit 1. Six foreign-key and participation rules are flagged although the diagram is correct, because values like `" D1"`, `"e1"`, `" 102  "`, `"p4"` and IDs with hidden zero-width characters no longer match exactly. |
| 4. Same dirty data, Method B | `--method B` | `Score: 17/17 rules valid (100%)`, exit 0: cleaning undoes the spaces, letter case and hidden characters. |

Expected output of step 2, the wrong diagram (exit code 1):

```text
Diagram 'toy-shop-wrong': 5 entities, 4 relationships, 18 rules
Data data/toy: 6 tables, 27 rows
Method A (strict)

RULE                          STATUS    BROKEN / CHECKED
key:Customer                  VALID          0 / 4
key:Order                     VALID          0 / 4
key:Product                   VALID          0 / 4
key:Department                VALID          0 / 3
key:Employee                  VALID          0 / 6
foreign_key:places            VALID          0 / 4
cardinality:places            VIOLATED       1 / 7
                              e.g. {'Customer': '1', 'Order partners': 2}
                              fix: places is not 1:1 in the data: change it to 1:N
participation:places.right    VALID          0 / 4
foreign_key:contains.left     VALID          0 / 6
foreign_key:contains.right    VALID          0 / 6
participation:contains.left   VALID          0 / 4
participation:contains.right  VIOLATED       1 / 4
                              e.g. {'row': 3, 'product_id': 'P4'}
                              fix: 1 Product row(s) never take part in contains: change right participation to partial
foreign_key:works_in          VALID          0 / 6
cardinality:works_in          VALID          0 / 6
participation:works_in.right  VALID          0 / 6
foreign_key:manages           VALID          0 / 3
cardinality:manages           VALID          0 / 6
participation:manages.right   VALID          0 / 3

Score: 16/18 rules valid (89%)
```

`BROKEN / CHECKED` counts the rows or entity instances that break the rule, out of those checked. For a 1:1 rule both directions are checked: `cardinality:places` looks at the 4 orders and the 3 customers who have orders, so 7, and only Alice breaks it. Each VIOLATED rule shows example rows (`e.g.`) and a suggested fix. The other 16 rules are VALID, so the diagram is right except for these two relationships.

`wrong_diagram.json` is `diagram.json` with two changes: `places` is 1:1 instead of 1:N, and the Product side of `contains` is total instead of partial. `data/toy_dirty/` is made by the dirt injector and can be remade with:

```bash
python -m bench.inject_dirty --data data/toy --diagram data/toy/diagram.json --kind fixable --rate 0.3 --out data/toy_dirty
```

`tests/test_demo.py` checks all four steps, so the demo cannot break unnoticed.

After generating the cases above, run the experiments from the repo root:

```bash
python -m bench.run_experiments --cases data/cases --out results/paper --dirt-rate 0.01 0.05 0.10 --seed 0
python -m bench.runtime --out results/paper --batch-rows 1000000
python -m bench.paper_figures --out results/paper
```

The accuracy runner compares the same cases and seed at each requested dirt rate. New case metadata stores paths relative to the case folder. The runner also reads older project-relative paths. It writes one row per case and setting in `case_scores.csv`. It pools the counts across cases to calculate precision, recall, and F1 in `metrics.csv`. Each dirty copy uses the correct diagram to choose which columns to change. All methods see the same copy. Precision is undefined when a method raises no flags. The raw CSV leaves it blank and Table 2 displays a dash. The stricter and looser thresholds use the same violation counts.

For runtime, each new copy gets its own key values and matching references. The row limit groups whole copies into batches that fit in memory. Northwind used one copy per batch at every scale, so Figure 4 measures throughput over independent copies. The timer covers the checks on every batch. Loading and copying are outside the timer. Use `--batch-rows 0` to check each scale in one pass on a machine with enough memory. The runtime CSV records the number of batches for every measurement.

The checked-in [benchmark results](results/paper/) include both input summaries for the tables, the per-case scores, all 18 timings, the figures, and [Nick’s poster slide](results/paper/results-slide.pptx). The paper run used 178 changed diagrams and 340 labeled violations. At 1% dirt across the three data versions, pooled F1 was 0.233 for A and 0.310, 0.479, and 0.920 for B at 0%, 1%, and 5%. At 5% dirt, B at 5% tolerance still led (0.498). At 10% dirt, B at zero tolerance narrowly led (0.278 versus 0.275 at 5% tolerance). Figure 3 shows pooled F1 across all three injection rates for the selected seed. Tables 2–3 and the left panel use the rate selected with `bench.paper_figures --dirt-rate` (default 1%).


Tests (no extra installs needed):

```bash
python -m unittest discover tests
```

## Paper

[`paper.docx`](paper.docx) is the source of our report, which is submitted separately as a PDF. It uses the class template: A4, one column, Times New Roman 10 pt.

| Section | Writer |
| --- | --- |
| Title, authors, Abstract | Dat |
| 1. Introduction | Minh |
| 2. Method (Figure 1 by Minh) | Dat, with Nick checking 2.4 |
| 3. Data (Table 1) | Thang |
| 4. Results (Tables 2–3, Figures 2–4), 5. Discussion | Nick |
| References, final formatting | Minh |

## Code layout

| Path | What it does | Owner | Status |
| --- | --- | --- | --- |
| `run.py` | Command-line entry point | Dat | Works |
| `erchecker/diagram.py` | Loads and validates the diagram JSON, lists its rules | Dat | Works |
| `erchecker/loader.py` | Loads a SQLite file or CSV folder into pandas | Dat | Works |
| `erchecker/checks.py` | The four checks; Method A and B settings | Dat | Works |
| `erchecker/report.py` | Text and JSON report | Dat | Works |
| `erchecker/clean.py` | Method B value cleaning | Nick | Works |
| `erchecker/draw.py` | ER diagram drawing with broken rules in red | Minh | Works |
| `make_figure1.py` | Figure 1 pipeline diagram for the paper | Minh | Added |
| `tests/` | Tests for the checks, clean and dirty data, exit codes, injectors, make_diagrams, scoring and scaling | Dat, Thang, Nick | See test command above |
| `bench/inject_errors.py` | Wrong diagrams plus labels | Thang | Works |
| `bench/inject_dirty.py` | Dirty copies of the data | Thang | Works |
| `bench/make_diagrams.py` | Correct diagram from a SQLite schema, checked against the data | Thang | Works |
| `bench/run_experiments.py` | Runs A and B and computes accuracy metrics | Nick | Works |
| `bench/runtime.py` | Scales the databases and times both methods | Nick | Implemented |
| `bench/paper_figures.py` | Builds Tables 2–3 and Figures 2–4 | Nick | Implemented |
| `data/toy/` | Toy tables (CSV), their correct diagram and a wrong diagram for the demo | Thang | Done |
| `data/toy_dirty/` | The toy tables with formatting noise, for the demo | Thang | Done |
| `data/diagrams/` | Correct diagrams for Chinook, Northwind, Sakila | Thang | Done, all VALID |
| `data/databases/` | Downloaded SQLite files (not in git) | Thang | See Setup |
| `docs/diagram-format.md` | Diagram JSON format and rule ids | Dat | Done |
| `poster/` | The mini poster: the PowerPoint file and the PDF we showed at the booth | Minh, Nick | Done |

Rule ids (for example `cardinality:places`) are shared by the checker, the error injector and the experiment runner, so keep them as defined in [docs/diagram-format.md](docs/diagram-format.md).
