# Models step: which model is each level

The ladder gives every role a level (ladder, Model levels). This step finds which of the vendor's current models is each level, from the vendor's own pages. The plugin ships the levels it found for Anthropic (`scripts/models.json`, refreshed with each release), so a project runs this step only for another vendor, or when the built-in levels are a month old; it records rows in the overrides file's Models section only where they differ from the built-in ones. Nothing here names a model: the pages do.

The script is `<plugin folder>/scripts/model_levels.py`; the vendors it knows, their pages and the notes readers are given about them, are in `vendors.json` beside it. A profile may name other pages for a vendor in its Models section; then pass them with `--vendors <file>`, a copy of `vendors.json` with those pages.

## Steps

1. **Vendor.** The vendor whose models the host runs agents on (Claude Code: `anthropic`). Show `python3 model_levels.py pages <vendor>`: these are the only pages read.
2. **Two readers, two different models.** Get the question with `python3 model_levels.py prompt <vendor>` (or with model IDs after it, to ask about those only). The main session answers it, reading the pages with its web tools; a fresh `researcher` agent, started on a model other than the main session's, answers the same question. Save each reply whole, as `{"reader": "<model that answered>", "answer": "<its whole reply>"}`, naming each reader by the full model ID it ran on (not an alias), so the script can tell the two apart, to two files in the working folder.
3. **Prices.** One reader answers `python3 model_levels.py price-prompt <vendor> <model IDs>`; save it the same way. It gives each model's prices (input, output, cache read and write, and those past a prompt length where the price changes), its context window and its default effort, which `handoff_before_new_work` (card 0019), `agent_level` and the budget read.
4. **Rows.** `python3 model_levels.py table <answer 1> <answer 2> --prices <prices> --on <today>` prints the Models rows, merging the two replies by the rules at the head of `model_levels.py`. Rows ending in `?` are open: show them to the human, who decides or leaves them out.
5. **Levels at an effort.** Only when a page itself says that a model at an effort matches the next model up: a `Level at effort` column with `<effort>: <level>` (decision 0032). A suggestion to compare the two is not such a statement.
6. **Start value.** For each level, the value the host accepts when an agent is started (`vendors.json`, `start_value`; in Claude Code the model's family alias). Add it to each confirmed row.
7. **Save.** Show the rows to the human; after their yes, write them to the profile's Models section with the pages read and the date.

## When to read again

- an agent fails to start on a recorded model, or the vendor marks it deprecated;
- the host offers a model the section doesn't place;
- the rows are older than the ladder's Defaults allow (Models read again after), or the human asks.

Until a new reading is confirmed, the recorded rows stay in use.
