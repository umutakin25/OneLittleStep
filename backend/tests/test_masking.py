import pytest

from app.ai.masking import MASK, mask_names


@pytest.mark.parametrize(
    "note, expected",
    [
        ("Deniz bugün kendi yaptı.", f"{MASK} bugün kendi yaptı."),
        ("deniz çok sevdi", f"{MASK} çok sevdi"),
        ("DENİZ yapamadı", f"{MASK} yapamadı"),
        ("DENIZ yapamadı", f"{MASK} yapamadı"),
        ("Deniz'in eli yoruldu", f"{MASK} eli yoruldu"),
        ("Deniz’e gösterdim", f"{MASK} gösterdim"),
        ("Denizle birlikte yaptık", f"{MASK} birlikte yaptık"),
        ("Bugün DENİZ'İN keyfi yoktu", f"Bugün {MASK} keyfi yoktu"),
        ("Önce ben gösterdim, sonra Deniz.", f"Önce ben gösterdim, sonra {MASK}."),
    ],
)
def test_masks_child_name_with_case_and_suffixes(note, expected):
    assert mask_names(note, ["Deniz"]) == expected


def test_does_not_mask_unrelated_words():
    text = "Akdeniz kıyısında oynadık"
    assert mask_names(text, ["Deniz"]) == text


def test_masked_note_contains_no_name_variant():
    note = "Deniz, Deniz'in, DENİZ, deniz'e, Denizcik"
    out = mask_names(note, ["Deniz"])
    assert "eniz" not in out.lower()
    assert out.count(MASK) == 5
