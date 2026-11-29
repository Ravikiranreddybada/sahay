from evals.distill.augment_hinglish import augment_examples


def test_m12_augmented_set_has_no_duplicate_of_training_set() -> None:
    base = [("track my order", "order_status")]
    augmented = augment_examples(base, {"order": "order ka"})
    assert len({text.casefold() for text, _ in base + augmented}) == len(base + augmented)


def test_m12_augmentation_preserves_label() -> None:
    augmented = augment_examples([("book a vaccine appointment", "vaccination_journey")], {"vaccine": "teeka"})
    assert augmented == [("book a teeka appointment", "vaccination_journey")]
