# ER Diagram Constraint Checker (CSCE 411 Final Project)

Given an ER diagram and its database, this tool checks every key, cardinality, participation and foreign-key rule in the diagram against the data. It marks each rule VALID or VIOLATED, shows the rows that prove it, and suggests a fix. We compare two ways of checking: a strict checker (Method A) and a clean-and-tolerant checker (Method B).

Team: Dat, Thang, Nick, Minh (defense team)

> **Before submission:** this README goes in the code zip. Replace the "Project plan" section with how to run the program, the toy input and the expected output.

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

[`paper.docx`](paper.docx) is the report, built from the class template (A4, one column, Times New Roman 10 pt). Every section has a yellow note saying who writes it and what goes there. Write your part in place of the note, then delete the note. Nothing highlighted in yellow may be left when we export `Report-CSE411-Dat-<Last>.pdf`.

| Section | Writer |
| --- | --- |
| Title, authors, Abstract | Dat |
| 1. Introduction | Minh |
| 2. Method (Figure 1 by Minh) | Dat, with Nick checking 2.4 |
| 3. Data (Table 1) | Thang |
| 4. Results (Tables 2–3, Figures 2–4), 5. Discussion | Nick |
| References, final formatting | Minh |

Git cannot merge two edits of a Word file. Before you edit, pull. Right after you save, commit and push, and tell the team so nobody edits an old copy.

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

Each stub's docstring says exactly what it must do. Rule ids (for example `cardinality:places`) are shared by the checker, the error injector and the experiment runner, so keep them as defined in [docs/diagram-format.md](docs/diagram-format.md).

## Project plan

### Project

**Title:** Validating ER Diagram Constraints Against Real Data: Strict vs. Clean-and-Tolerant Checking

| Part | What it is |
| --- | --- |
| Input | `diagram.json` (entities, primary keys, relationships with cardinality 1:1 / 1:N / M:N and total or partial participation) + a SQLite file or a folder of CSVs |
| Checks | Key (unique, never empty) · Cardinality (e.g. diagram says 1:1 but a customer has 3 orders) · Participation (e.g. every employee must have a department) · Foreign key (every value exists in the target table) |
| Output | VALID / VIOLATED per rule, evidence rows, suggested fix, overall score, and the ER diagram drawn with broken rules in red |
| Method A: strict | Exact value matching; one bad row flags the rule |
| Method B: clean + tolerant | Trims spaces, ignores case, removes hidden characters; flags a rule only if more than X% of rows break it (X = 0%, 1%, 5%) |
| Data | Chinook, Northwind, Sakila (free SQLite databases); their real schemas are the correct diagrams |
| Test cases | Error injector changes one rule per case and labels it with every rule that change breaks (hundreds of cases) |
| Dirt | Fixable (spaces, case changes, hidden characters) and unfixable (typos, deleted rows) |
| Metrics | Precision, recall, F1 (overall, per error type, per data version), runtime on 1x / 10x / 100x copies |
| Tools | Python, pandas, SQLite, matplotlib, networkx. No paid API, no LLM. |

Both methods are one checker with two settings: Method A uses no cleaning and threshold 0; Method B turns both on.

### Timeline

| When | What must be done |
| --- | --- |
| Tue Dec 1 | Dat: the 4 checks, and check Canvas for the paper deadline. Nick: Method B cleaning. Thang: 3 databases, 3 correct diagrams, both injectors. |
| Wed Dec 2 | Thang: generate the test cases, plus a wrong toy diagram and dirty toy rows for the demo. Nick: experiment runner and 10x / 100x copies. Minh: diagram drawing. |
| Thu Dec 3 | Nick: full runs, tables and figures. Thang: Data section. |
| Fri Dec 4 | Code freeze |
| Sat–Sun Dec 5–6 | Paper sections drafted; poster final (.pptx + PDF) |
| Dec 7–11 | Booths |

### How we score the methods

- **Correct answers are sets.** One diagram change often breaks several rules (a new key also breaks the foreign keys pointing at that entity). A case's correct answer is every rule that is VIOLATED on the changed diagram but VALID on the correct one, both checked with Method A on the clean data. `labels.csv` has one row per case and rule.
- **Correct diagrams must be clean.** Every rule of a correct diagram must be VALID on its clean data. If a real database breaks a rule, loosen that rule in the correct diagram.
- **Three data versions.** Clean, fixable dirt and unfixable dirt. Both methods are reported on all three, so Method B does not win by design.
- **Dirt never changes the correct answers.** We ask whether the diagram is wrong, not whether every row is clean. Method A flagging a correct rule because of a few typos is a false positive; Method B's threshold ignoring them is correct. (Team to confirm.)
- **Runtime.** Time each method on copies of each database with every table repeated 10x and 100x.

Full rules: [docs/diagram-format.md](docs/diagram-format.md), "Correct answers for test cases".

### Things to fix

- [ ] **Poster in PowerPoint.** The rubric says "Powerpoint document" and takes up to −50 if it is missing. Build a .pptx, then export a PDF of the exact booth version for the zip.
- [x] **Class paper template, not IEEE.** A4, one column, Times New Roman 10 pt, numbered capital headings ("1. INTRODUCTION"), table captions above tables, figure captions below figures, equations numbered on the right.
- [x] **Delete every template placeholder.** "Please use this template…", "A B Author1…", the sample addresses and emails, "TABLE here", "IMAGE or DIAGRAM here", the NOTE about references, and all sample references.
- [x] **Authors.** All four full names, department, university and emails.
- [x] **No LLM in Method B.** We have no API key and spend no money, so Method B is the clean + tolerant checker.
- [x] **Look less "trivial" for the complexity multiplier.** One command runs end to end on any SQLite database, and the tool draws the ER diagram with broken rules in red.
- [ ] **Avoid AI-misuse penalties (−6 each).** Rewrite any drafted text in your own words, open every reference to confirm it exists, make every number match a real run, and check the PDF for strange symbols or leftover text.
- [ ] **Code submission rules.** Source code inside the zip (no GitHub links), plus a README with how to run it, toy input and expected output.
- [ ] **Booth grading.** At least 6 visitors must grade us, and we must grade at least 4 other groups.

### Who does what

Each person owns one part of the code, writes the paper section about that part, and must be able to explain both methods at the booth.

| Person | Role | Code | Paper | Poster and booth |
| --- | --- | --- | --- | --- |
| Dat | Lead, integration, submitter | Diagram JSON format, loader, Method A checker, suggested fixes, `run.py` | 2. Method, Abstract | Live demo laptop |
| Thang | Data and test cases | 3 databases, 3 correct diagrams, toy data, error and dirty-data injectors | 3. Data, Table 1 | Data slide |
| Nick | Method B and experiments | Cleaning, threshold, experiment runner, metrics | 4. Results, 5. Discussion, Tables 2–3, Figures 2–4 | Results slide |
| Minh | Poster, visuals, paper editor | Red-edge ER diagram drawing, Figure 1 pipeline diagram | 1. Introduction, References, final formatting | PowerPoint poster, demo script, Q&A sheet |

#### Dat

- [x] Write the diagram JSON format with one example and share it with the team
- [x] Loader: SQLite or CSV folder into pandas
- [x] Method A: key, cardinality, participation and foreign-key checks, each with evidence rows and a suggested fix (due Tue Dec 1)
- [x] All 4 checks read compared columns through `read_columns()`, so Method B cleaning applies everywhere
- [x] Check Canvas for the paper deadline (Tue Dec 1)
- [x] Let the checker take `normalize` and `threshold` settings so Nick's Method B plugs in
- [x] `run.py`: one command produces the report
- [x] Merge everyone's code and test end to end on the toy data
- [x] README: how to run, toy input, expected output
- [x] Paper: Method section
- [x] Paper: Abstract (after the results are in)
- [ ] Build the final zip and submit both files

#### Thang

- [x] Download Chinook, Northwind and Sakila as SQLite files
- [x] Write the correct diagram JSON for each database
- [x] Make sure each correct diagram is all VALID on its clean data
- [x] Toy demo: a wrong toy diagram and some dirty toy rows, so the booth demo shows red
- [x] Error injector: flip cardinality, flip participation, wrong key, wrong foreign-key target; label each case with every rule it breaks (one `labels.csv` row per case and rule)
- [x] Dirty-data injector: fixable dirt (extra spaces, case changes, hidden characters) and unfixable dirt (typos, deleted rows)
- [x] Generate the full set of test cases
- [x] Paper: Data section and Table 1 (tables, rows and relationships per database)

#### Nick

- [x] Cleaning function: trim spaces, ignore case, normalize Unicode, remove zero-width characters (due Tue Dec 1)
- [x] Threshold logic for X = 0%, 1%, 5%
- [x] Experiment runner: run Method A and Method B on every test case, on clean, fixable-dirt and unfixable-dirt data; score against each case's set of correct rules
- [x] 10x and 100x copies of each database (keys renumbered so they stay unique)
- [x] Metrics: precision, recall and F1, overall, per error type and per data version; runtime on 1x, 10x and 100x
- [x] Tables 2–3 and Figures 2–4 with matplotlib
- [x] Paper: Results and Discussion

#### Minh

- [x] Set up the paper in the class template and remove all placeholders
- [x] Figure 1: pipeline diagram (diagram + data → checks → report)
- [x] Red-edge ER diagram drawing with networkx and matplotlib (broken rules in red, fix as a label)
- [ ] PowerPoint poster, 6+ slides: title and members, motivation, method, data, results, highlights; export a PDF
- [ ] Booth demo script and Q&A sheet
- [x] Paper: Introduction and References (open every reference to confirm it exists)
- [ ] Final formatting pass and AI-misuse check on the whole paper

### Rubric

Peer review is 25 points (5 rows × 5), multiplied by a complexity factor from 91% to 100%. Missing paper, PowerPoint or code each costs up to −50.

| Row | What 5/5 needs | How we get it |
| --- | --- | --- |
| A. Title, motivation | Clear title, problem and motivation | Documentation drifts from real data, and code built on a wrong diagram has bugs. One concrete example on the poster: diagram says 1:1, a customer has 3 orders. |
| B. Methods | Clear design; input and output useful in a real project | Show diagram JSON in, report out. Explain why Method B beats the dirty-data tricks. |
| C. Data and results | A working tool with solid test results | Live demo on a laptop; every number from real runs on 3 databases. |
| D. Highlights | Unique, interesting, effective | Red-edge ER diagram with suggested fixes; visitors break a diagram and watch the tool catch it. |
| E. Overall, Q&A | Completed project, team answers well | Every teammate can explain both methods and the Q&A sheet. |
| Complexity multiplier | Real-world fit, enough data for comparisons, fully automated, hard to copy | One command on any SQLite database; hundreds of test cases; F1 vs. threshold trade-off. |

### Submission checklist

Dat submits one copy for the team, as two separate uploads named with the submitter's name.

- [ ] **Report-CSE411-Dat-&lt;Last&gt;.pdf**: class template, 5–7 pages, all four authors, Abstract through References, at least 2 tables and 3 figures in Results
- [ ] **Code-CSE411-Dat-&lt;Last&gt;.zip** containing:
    - [ ] Source code (no GitHub links)
    - [ ] Poster PDF, the exact version shown at the booth
    - [ ] README: how to run, toy input, expected output
    - [ ] Toy data
- [ ] PowerPoint poster file kept and ready to show

### Open questions

- [x] When is the final submission deadline? (Dat checks Canvas on Tue Dec 1.)
- [x] Team: agree on "How we score the methods", especially that dirt never changes the correct answers
- [ ] Which day in Dec 7–11 is our booth, and what is our Team ID?
- [x] Full names and emails for Thang, Nick and Minh, for the author block
- [ ] Does the PowerPoint itself also need to be uploaded, or only the PDF inside the zip?
