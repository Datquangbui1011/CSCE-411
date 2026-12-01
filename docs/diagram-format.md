# Diagram JSON format

Each ER diagram is one JSON file. The checker reads it, turns it into a list of rules, and tests every rule against the data. Rule ids are also the labels for test cases, so the error injector, the checker and the experiment runner all use the same ids.

## Example

A shortened version of [`data/toy/diagram.json`](../data/toy/diagram.json):

```json
{
  "name": "toy-shop",
  "entities": [
    {"name": "Customer", "table": "customers", "key": ["customer_id"]},
    {"name": "Order",    "table": "orders",    "key": ["order_id"]},
    {"name": "Product",  "table": "products",  "key": ["product_id"]}
  ],
  "relationships": [
    {
      "name": "places",
      "left":  {"entity": "Customer", "participation": "partial"},
      "right": {"entity": "Order",    "participation": "total"},
      "cardinality": "1:N",
      "via": {"type": "foreign_key", "table": "orders", "columns": ["customer_id"]}
    },
    {
      "name": "contains",
      "left":  {"entity": "Order",   "participation": "total"},
      "right": {"entity": "Product", "participation": "partial"},
      "cardinality": "M:N",
      "via": {"type": "junction", "table": "order_items",
              "left_columns": ["order_id"], "right_columns": ["product_id"]}
    }
  ]
}
```

It reads as: a customer places any number of orders, and every order belongs to exactly one customer. An order contains one or more products, and a product can be in any number of orders.

## Fields

### Top level

| Field | Type | Meaning |
| --- | --- | --- |
| `name` | string | Name of the diagram |
| `entities` | list | Entity sets (at least one) |
| `relationships` | list | Binary relationships between entities |

### Entity

| Field | Type | Meaning |
| --- | --- | --- |
| `name` | string | Unique entity name, e.g. `"Customer"` |
| `table` | string | Table that holds the entity. For a CSV folder, the file name without `.csv` |
| `key` | list of strings | Primary key column(s) |

### Relationship

| Field | Type | Meaning |
| --- | --- | --- |
| `name` | string | Unique relationship name, e.g. `"places"` |
| `left`, `right` | object | `{"entity": <entity name>, "participation": "total" or "partial"}`. Total means every instance of that entity must take part. |
| `cardinality` | `"1:1"`, `"1:N"` or `"M:N"` | Read left to right. `"1:N"` means one left instance relates to many right instances, and each right instance relates to at most one left instance. Put the "one" side on the left. |
| `via` | object | How the relationship is stored in the data (below) |

### `via`: how a relationship is stored

**Foreign key** (for 1:1 and 1:N):

```json
{"type": "foreign_key", "table": "orders", "columns": ["customer_id"]}
```

The foreign key lives in the **right** entity's table and points to the **left** entity's key. `table` must be the right entity's table, and `columns` must have as many columns as the left entity's key. This also works when an entity relates to itself (for example, Employee supervises Employee).

**Junction table** (required for M:N, allowed for any cardinality):

```json
{"type": "junction", "table": "order_items", "left_columns": ["order_id"], "right_columns": ["product_id"]}
```

`left_columns` point to the left entity's key and `right_columns` point to the right entity's key.

## Rules the checker builds

| Rule id | Built for | Holds when |
| --- | --- | --- |
| `key:<Entity>` | every entity | key values are never empty and never repeat |
| `foreign_key:<Relationship>` | `via` = foreign key | every non-empty foreign-key value exists in the left entity's key |
| `foreign_key:<Relationship>.left` and `.right` | `via` = junction | every value in that side's junction columns exists in that side's key |
| `cardinality:<Relationship>` | 1:1 and 1:N | 1:N: each right instance relates to at most one left instance. 1:1: that, and each left instance relates to at most one right instance. |
| `participation:<Relationship>.left` or `.right` | each side marked total | every instance of that side's entity takes part at least once |

M:N has no cardinality rule, and a partial side has no participation rule, because data can never break them. A diagram that is looser than the data (for example, it says M:N but the data is really 1:N) is valid, not an error. The report can add a note suggesting the tighter cardinality.

For a 1:N relationship stored as a foreign key, the cardinality rule always holds, because one foreign-key column can only hold one value. It can break when the same relationship is stored in a junction table, or when the diagram says 1:1.

## Which injected errors the data can catch

The data can only contradict a change that makes a rule stricter:

| Error type | Change to the correct diagram | Rules it usually breaks |
| --- | --- | --- |
| cardinality | 1:N to 1:1, or M:N to 1:N | `cardinality:<Relationship>` |
| participation | partial to total | `participation:<Relationship>.<side>` |
| key | key replaced by a column that has repeated values | `key:<Entity>`, plus the foreign-key rules of relationships that point at that entity |
| foreign_key | relationship's left entity replaced by another entity whose key has the same number of columns | `foreign_key:<Relationship>` (`foreign_key:<Relationship>.left` for a junction table), often that relationship's participation and cardinality rules too |

## Correct answers for test cases

- **A case's correct answer is a set of rules.** One change often breaks several rules, so the correct answer is every rule that is VIOLATED on the changed diagram but VALID on the correct diagram, both checked with Method A on the clean data. `labels.csv` has one row per case and rule. A case whose set is empty is dropped, because the data cannot show that change.
- **Correct diagrams must be clean.** Every rule of a correct diagram must be VALID on its clean data. If a real database breaks a rule, loosen that rule in the correct diagram (for example, total to partial).
- **Dirt never changes the correct answers.** Dirt is added after labeling, in two kinds. Fixable dirt (extra spaces, letter case, invisible characters) is removed by Method B's cleaning. Unfixable dirt (typos, deleted rows) is not removed by anything. The question is whether the diagram is wrong, not whether every row is clean. So a method that flags a correct rule because of a few dirty rows scores a false positive, and Method B's threshold ignoring them scores correct.
