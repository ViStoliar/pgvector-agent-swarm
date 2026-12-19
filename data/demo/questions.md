# Demo questions for `lighthouse.md`

The text is fictional, so no model can know the answers from training data: a correct answer proves
that the search found the passage. Use `--no-code` (or untick "Generate and test SQL" in the UI).

| Question | Expected answer |
|---|---|
| How tall is the lighthouse? | 32 meters |
| How many steps lead to the lamp room? | 148 |
| Who was the first keeper? | Anna Holt |
| When was the lighthouse built? | 1892 |
| How far can the light be seen? | 28 kilometers |
| When is it open to visitors? | April to October, every day except Monday |
| How much is an adult ticket? | 6 euros |
| Are dogs allowed inside the tower? | No, only in the garden |
| When is the harbor festival? | The first Saturday of June |
| How tall is the Eiffel Tower? | Should be refused: the text does not say |

```bash
pgswarm ingest data/demo/lighthouse.md --source "Lighthouse demo"
pgswarm ask "Who was the first keeper of the lighthouse?" --no-code
```

Remove it again with:

```bash
docker compose exec db psql -U pgswarm -d pgswarm -c "DELETE FROM documents WHERE source = 'Lighthouse demo'"
```
