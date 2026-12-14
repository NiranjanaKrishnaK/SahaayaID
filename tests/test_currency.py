from sahaaya.ui.application import format_inr


def test_indian_rupee_grouping_and_paise():
    assert format_inr(100000)=="₹1,000.00"
    assert format_inr(1000000)=="₹10,000.00"
    assert format_inr(10000000)=="₹1,00,000.00"
    assert format_inr(100000000)=="₹10,00,000.00"
    assert format_inr(1255000000)=="₹1,25,50,000.00"
    assert format_inr(1255000000,decimals=False)=="₹1,25,50,000"
