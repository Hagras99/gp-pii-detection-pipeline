"""Exercise original-coordinate token projection without model inference."""

import json
import os
from collections import Counter
from pathlib import Path
import unittest

from app.evaluation.deberta_boundaries import (
    WINDOW_STRIDE, aligned_training_windows, canonical_spans, decode, training_tags,
)


def grouped_hits(offsets, tags):
    hits = []
    previous = None
    for (start, end), tag in zip(offsets, tags, strict=True):
        if tag in (None, "O"):
            previous = None
            continue
        prefix, kind = tag.split("-", 1)
        if prefix == "I" and previous == kind:
            hits[-1]["end"] = end
        else:
            hits.append({"start": start, "end": end, "entity_group": kind})
        previous = kind
    return hits


class DebertaBoundaryTests(unittest.TestCase):
    def test_leading_space_and_meaningful_url_slash(self):
        text = "Call Amira. See https://example.test/ "
        name_start = text.index("Amira")
        url_start = text.index("https")
        raw = [(name_start, name_start + 5, "PERSON"), (url_start, len(text), "URL")]
        offsets = [(name_start - 1, name_start + 5), (url_start, len(text) - 1)]

        def tokenizer(_text, **kwargs):
            if kwargs.get("return_overflowing_tokens"):
                return {"input_ids": [[1, 2, 3]], "offset_mapping": [[(0, 0), *offsets]]}
            return {"offset_mapping": offsets}

        tags = {0: "O", 1: "B-PERSON", 2: "B-URL"}
        windows = list(aligned_training_windows(tokenizer, text, raw, {tag: i for i, tag in tags.items()}))
        self.assertEqual(windows[0]["labels"], [-100, 1, 2])
        hits = grouped_hits(offsets, [tags[i] for i in windows[0]["labels"][1:]])

        def detector(_text, *, stride):
            self.assertEqual(stride, WINDOW_STRIDE)
            return hits

        self.assertEqual(decode(detector, text), [(name_start, name_start + 5, "PERSON"), (url_start, len(text) - 1, "URL")])

    def test_non_trimmed_mid_token_and_conflicting_types_are_ignored(self):
        self.assertEqual(training_tags("Account", [(0, 7)], [(2, 7, "PERSON")]), {(0, 7): None})
        self.assertEqual(
            training_tags("Amira", [(0, 5)], [(0, 5, "PERSON"), (0, 5, "ORGANIZATION")]),
            {(0, 5): None},
        )

    def test_balanced_training_rows(self):
        corpus_path = os.environ.get("PII_BOUNDARY_CORPUS")
        index_path = os.environ.get("PII_BOUNDARY_INDEX")
        if not corpus_path or not index_path:
            self.skipTest("Set PII_BOUNDARY_CORPUS and PII_BOUNDARY_INDEX to run the 300-row check")
        groups = json.loads(Path(index_path).read_text())["groups"]
        train = {key for group in groups.values() for key in group["train"]}
        evaluation = {key for group in groups.values() for split in ("debug", "decision") for key in group[split]}
        self.assertFalse(train & evaluation)
        tested = Counter()
        with Path(corpus_path).open() as corpus:
            for line in corpus:
                row = json.loads(line)
                dataset = row["dataset"]
                if dataset not in groups or tested[dataset] == 100 or row["id"] not in train:
                    continue
                text = row["text"]
                expected = canonical_spans(text, row.get("gold", ()))
                if not expected or any(end > nxt for (_, end, _), (nxt, _, _) in zip(expected, expected[1:])):
                    continue
                # Character offsets isolate conversion and decoding from tokenizer versions.
                offsets = [(i, i + 1) for i in range(len(text))]
                tags = training_tags(text, offsets, row["gold"])
                hits = grouped_hits(offsets, (tags.get(offset, "O") for offset in offsets))
                self.assertEqual(decode(lambda _text, **_kwargs: hits, text), expected, row["id"])
                tested[dataset] += 1
                if sum(tested.values()) == 300:
                    break
        self.assertEqual(tested, {"ai4privacy": 100, "gretel": 100, "mishra": 100})
