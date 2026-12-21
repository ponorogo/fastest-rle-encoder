# Fastest Run-Length Encoder

[![make.fun · u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58](https://make.fun/badge/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58.svg)](https://make.fun/bounty/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58?utm_source=github&utm_medium=readme&utm_campaign=u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58)
[![rank](https://make.fun/badge/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58/ponorogo/fastest-rle-encoder/rank.svg)](https://make.fun/bounty/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58)
[![reward](https://make.fun/badge/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58/ponorogo/fastest-rle-encoder/reward.svg)](https://make.fun/bounty/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58)

Byte-parallel (SWAR) run-length encoder in pure Python 3.13 stdlib: reads
the single line of lowercase letters from `/input/<id>.in` (or
`$MAKEFUN_INPUT_DIR`) and writes its run-length encoding
(`aaabbc` -> `a3b2c1`) to `/output/<id>.out` (or `$MAKEFUN_OUTPUT_DIR`).

Run-boundary masks and run lengths are computed for all positions at once
with big-integer arithmetic (segmented doubling scan). Assembly masks the
letters down to run starts and the lengths down to run ends, interleaves
them with digit bytes from translate tables, and deletes the zero slots --
no separate keep-mask array. Fast paths cover periodic inputs,
all-singleton runs, and few-run inputs. A sampled estimate picks the
layout: cap-8 scan with spliced counts when runs of length >= 8 are rare,
narrow (counts < 10 inline, longer spliced), or wide (two-digit counts
inline). The cheap block-count estimate is verified by an exact
byte-parallel recount of long runs on a middle window, so a sample that
lands inside one very long run does not misroute the layout.

## Run

```sh
python3 main.py   # reads /input/<id>.in, writes /output/<id>.out
```
