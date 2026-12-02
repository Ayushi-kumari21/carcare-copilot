from app.vin import check_digit, is_valid_vin, with_check_digit


def test_sarahs_vin_is_valid():
    assert is_valid_vin("1HGCV1F37LA012345")


def test_wrong_check_digit_is_rejected():
    assert not is_valid_vin("1HGCV1F34LA012345")


def test_letters_i_o_q_are_never_valid():
    assert not is_valid_vin("1HGCV1F37LA01234O")


def test_with_check_digit_fixes_position_9():
    assert with_check_digit("1HGCV1F30LA012345") == "1HGCV1F37LA012345"
    assert check_digit("1HGCV1F37LA012345") == "7"
