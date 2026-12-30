# Test results

Long-chat tests of the Salience SDK. Each page has the setup, the results, what they do and don't show, and every
question with the judge's verdict for each setup.

| Test | Messages | Questions | Headline |
|---|---|---|---|
| [1,000-message test](1k-message-test.md) | 1,000 | 21 facts + 12 code | Salience 50K matched Sonnet reading the whole chat (20 vs 20); with a warm cache the whole chat was cheaper per answer |
| [10,000-message test](10k-message-test.md) | 10,000 (~2.9M tokens) | 40 facts | Newest messages only 8/40; Salience 36/40 (38 improved); running summary 39/40 |
| [100,000-message test](100k-message-test.md) | 100,000 (~18M tokens) | 120 different questions | Newest only 63; vector 107; Salience 117 at $0.59; running summary 117 at $4.52 |

**How the tests work.** A script generates one long project chat in which decisions change along the way. At fixed
points it asks a question whose right answer depends on the values in force at that moment. Each setup answers from
its own context; a blind judge (Claude Opus; DeepSeek V4 Pro with 3 votes in the 100,000-message test) grades every answer against a fixed list of facts, without seeing which
setup wrote it.

**Honest limits.** One generated chat per test and one run per setup. Differences of 1-3 answers are within
run-to-run noise. In the 10,000-message chat the assistant replies are templates, not real model replies. Costs are
list prices computed from token counts on the dates given.

**Run the 10,000-message test yourself.** Its generator, runner, judge, the raw answers and every verdict are in
[benchmarks/10k-message-test](../../benchmarks/10k-message-test/README.md): check our numbers for free in seconds, see
how marking a memory changes what gets picked, or run every strategy again (including plain vector search) with your
own Claude Code. The 1,000-message test's scripts are not published. The project in the chats is named generically here.
