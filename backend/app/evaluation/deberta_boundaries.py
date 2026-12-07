"""Character boundaries shared by the DeBERTa pilot's targets and predictions."""

import unicodedata

WINDOW_SIZE = 512
WINDOW_STRIDE = 64
PRESERVE_PUNCTUATION = frozenset({
    "URL", "EMAIL_ADDRESS", "USERNAME", "IP_ADDRESS", "CREDIT_CARD",
    "NATIONAL_ID", "PHONE_NUMBER",
})


def canonical_edge(text, start, end, kind):
    """Trim span edges in the original text coordinate system."""
    def removable(char):
        return char.isspace() or (
            kind not in PRESERVE_PUNCTUATION and unicodedata.category(char).startswith("P")
        )

    while start < end and removable(text[start]):
        start += 1
    while start < end and removable(text[end - 1]):
        end -= 1
    return start, end


def canonical_spans(text, spans):
    result = set()
    for start, end, kind in spans:
        if not 0 <= start <= end <= len(text):
            raise ValueError("Span offsets fall outside the source text")
        start, end = canonical_edge(text, start, end, kind)
        if start < end:
            result.add((start, end, kind))
    return sorted(result)


def training_tags(text, offsets, spans):
    """Assign BIO tags by token overlap and ignore ambiguous supervision."""
    targets = {}
    for start, end, kind in canonical_spans(text, spans):
        hits = [(a, b) for a, b in offsets if a < b and a < end and start < b]
        if not hits:
            continue
        aligned = canonical_edge(text, hits[0][0], hits[-1][1], kind) == (start, end)
        for index, offset in enumerate(hits):
            tag = (("B-" if index == 0 else "I-") + kind) if aligned else None
            if offset in targets and targets[offset] != tag:
                tag = None
            targets[offset] = tag
    return targets


def aligned_training_windows(tokenizer, text, spans, label_ids):
    full = tokenizer(text, add_special_tokens=False, return_offsets_mapping=True, verbose=False)
    targets = training_tags(text, full["offset_mapping"], spans)
    windows = tokenizer(
        text, truncation=True, max_length=WINDOW_SIZE, stride=WINDOW_STRIDE,
        return_overflowing_tokens=True, return_offsets_mapping=True,
    )
    for ids, offsets in zip(windows["input_ids"], windows["offset_mapping"], strict=True):
        labels = []
        for start, end in offsets:
            tag = targets.get((start, end), "O")
            labels.append(-100 if start == end or tag is None else label_ids[tag])
        yield {"input_ids": ids, "labels": labels}


def decode(detector, text):
    hits = detector(text, stride=WINDOW_STRIDE)
    return canonical_spans(
        text,
        ((hit["start"], hit["end"], hit["entity_group"]) for hit in hits),
    )
