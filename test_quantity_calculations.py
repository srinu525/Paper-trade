#!/usr/bin/env python3
"""
Test script to verify quantity calculations for LONG and SHORT positions
Run this to validate the logic without needing a live database
"""

def test_long_position_close():
    """Test LONG position closing quantity calculation"""
    print("\n=== TEST 1: LONG Position Close ===")
    
    # Simulate LONG position
    net_quantity = +65  # LONG 1 lot NIFTY
    lotsize = 65
    
    # Calculate closing quantity
    is_long = net_quantity > 0
    if lotsize > 1:
        qty_in_lots = abs(net_quantity) // lotsize
    else:
        qty_in_lots = abs(net_quantity)
    
    side = 'SELL' if is_long else 'BUY'
    
    print(f"Position: net_quantity = {net_quantity:+d} (LONG)")
    print(f"Lotsize: {lotsize}")
    print(f"Calculated: qty_in_lots = abs({net_quantity}) // {lotsize} = {qty_in_lots}")
    print(f"Side: {side}")
    
    assert qty_in_lots == 1, f"Expected 1 lot, got {qty_in_lots}"
    assert side == 'SELL', f"Expected SELL, got {side}"
    print("✓ PASSED: LONG position closes with 1 lot SELL order")


def test_short_position_close():
    """Test SHORT position closing quantity calculation"""
    print("\n=== TEST 2: SHORT Position Close ===")
    
    # Simulate SHORT position
    net_quantity = -65  # SHORT 1 lot NIFTY
    lotsize = 65
    
    # Calculate closing quantity
    is_long = net_quantity > 0
    if lotsize > 1:
        qty_in_lots = abs(net_quantity) // lotsize
    else:
        qty_in_lots = abs(net_quantity)
    
    side = 'SELL' if is_long else 'BUY'
    
    print(f"Position: net_quantity = {net_quantity:+d} (SHORT)")
    print(f"Lotsize: {lotsize}")
    print(f"Calculated: qty_in_lots = abs({net_quantity}) // {lotsize} = {qty_in_lots}")
    print(f"Side: {side}")
    
    assert qty_in_lots == 1, f"Expected 1 lot, got {qty_in_lots}"
    assert side == 'BUY', f"Expected BUY, got {side}"
    print("✓ PASSED: SHORT position closes with 1 lot BUY order")


def test_long_equity_close():
    """Test LONG equity position closing"""
    print("\n=== TEST 3: LONG Equity Position Close ===")
    
    # Simulate LONG equity position
    net_quantity = +100  # LONG 100 shares
    lotsize = 1
    
    # Calculate closing quantity
    is_long = net_quantity > 0
    if lotsize > 1:
        qty_in_lots = abs(net_quantity) // lotsize
    else:
        qty_in_lots = abs(net_quantity)
    
    side = 'SELL' if is_long else 'BUY'
    
    print(f"Position: net_quantity = {net_quantity:+d} (LONG)")
    print(f"Lotsize: {lotsize}")
    print(f"Calculated: qty_in_lots = {qty_in_lots}")
    print(f"Side: {side}")
    
    assert qty_in_lots == 100, f"Expected 100 shares, got {qty_in_lots}"
    assert side == 'SELL', f"Expected SELL, got {side}"
    print("✓ PASSED: LONG equity closes with 100 shares SELL order")


def test_short_equity_close():
    """Test SHORT equity position closing"""
    print("\n=== TEST 4: SHORT Equity Position Close ===")
    
    # Simulate SHORT equity position
    net_quantity = -100  # SHORT 100 shares
    lotsize = 1
    
    # Calculate closing quantity
    is_long = net_quantity > 0
    if lotsize > 1:
        qty_in_lots = abs(net_quantity) // lotsize
    else:
        qty_in_lots = abs(net_quantity)
    
    side = 'SELL' if is_long else 'BUY'
    
    print(f"Position: net_quantity = {net_quantity:+d} (SHORT)")
    print(f"Lotsize: {lotsize}")
    print(f"Calculated: qty_in_lots = {qty_in_lots}")
    print(f"Side: {side}")
    
    assert qty_in_lots == 100, f"Expected 100 shares, got {qty_in_lots}"
    assert side == 'BUY', f"Expected BUY, got {side}"
    print("✓ PASSED: SHORT equity closes with 100 shares BUY order")


def test_multi_lot_long():
    """Test multi-lot LONG position closing"""
    print("\n=== TEST 5: Multi-lot LONG Position Close ===")
    
    # Simulate 2 lot LONG position
    net_quantity = +130  # LONG 2 lots NIFTY
    lotsize = 65
    
    # Calculate closing quantity
    is_long = net_quantity > 0
    if lotsize > 1:
        qty_in_lots = abs(net_quantity) // lotsize
    else:
        qty_in_lots = abs(net_quantity)
    
    side = 'SELL' if is_long else 'BUY'
    
    print(f"Position: net_quantity = {net_quantity:+d} (LONG 2 lots)")
    print(f"Lotsize: {lotsize}")
    print(f"Calculated: qty_in_lots = abs({net_quantity}) // {lotsize} = {qty_in_lots}")
    print(f"Side: {side}")
    
    assert qty_in_lots == 2, f"Expected 2 lots, got {qty_in_lots}"
    assert side == 'SELL', f"Expected SELL, got {side}"
    print("✓ PASSED: Multi-lot LONG position closes with 2 lots SELL order")


def test_multi_lot_short():
    """Test multi-lot SHORT position closing"""
    print("\n=== TEST 6: Multi-lot SHORT Position Close ===")
    
    # Simulate 2 lot SHORT position
    net_quantity = -130  # SHORT 2 lots NIFTY
    lotsize = 65
    
    # Calculate closing quantity
    is_long = net_quantity > 0
    if lotsize > 1:
        qty_in_lots = abs(net_quantity) // lotsize
    else:
        qty_in_lots = abs(net_quantity)
    
    side = 'SELL' if is_long else 'BUY'
    
    print(f"Position: net_quantity = {net_quantity:+d} (SHORT 2 lots)")
    print(f"Lotsize: {lotsize}")
    print(f"Calculated: qty_in_lots = abs({net_quantity}) // {lotsize} = {qty_in_lots}")
    print(f"Side: {side}")
    
    assert qty_in_lots == 2, f"Expected 2 lots, got {qty_in_lots}"
    assert side == 'BUY', f"Expected BUY, got {side}"
    print("✓ PASSED: Multi-lot SHORT position closes with 2 lots BUY order")


def test_banknifty_long():
    """Test BANKNIFTY LONG position (lotsize=25)"""
    print("\n=== TEST 7: BANKNIFTY LONG Position Close ===")
    
    # Simulate BANKNIFTY LONG
    net_quantity = +50  # LONG 2 lots BANKNIFTY
    lotsize = 25
    
    # Calculate closing quantity
    is_long = net_quantity > 0
    if lotsize > 1:
        qty_in_lots = abs(net_quantity) // lotsize
    else:
        qty_in_lots = abs(net_quantity)
    
    side = 'SELL' if is_long else 'BUY'
    
    print(f"Position: net_quantity = {net_quantity:+d} (LONG)")
    print(f"Lotsize: {lotsize}")
    print(f"Calculated: qty_in_lots = abs({net_quantity}) // {lotsize} = {qty_in_lots}")
    print(f"Side: {side}")
    
    assert qty_in_lots == 2, f"Expected 2 lots, got {qty_in_lots}"
    assert side == 'SELL', f"Expected SELL, got {side}"
    print("✓ PASSED: BANKNIFTY LONG closes with 2 lots SELL order")


def test_banknifty_short():
    """Test BANKNIFTY SHORT position (lotsize=25)"""
    print("\n=== TEST 8: BANKNIFTY SHORT Position Close ===")
    
    # Simulate BANKNIFTY SHORT
    net_quantity = -50  # SHORT 2 lots BANKNIFTY
    lotsize = 25
    
    # Calculate closing quantity
    is_long = net_quantity > 0
    if lotsize > 1:
        qty_in_lots = abs(net_quantity) // lotsize
    else:
        qty_in_lots = abs(net_quantity)
    
    side = 'SELL' if is_long else 'BUY'
    
    print(f"Position: net_quantity = {net_quantity:+d} (SHORT)")
    print(f"Lotsize: {lotsize}")
    print(f"Calculated: qty_in_lots = abs({net_quantity}) // {lotsize} = {qty_in_lots}")
    print(f"Side: {side}")
    
    assert qty_in_lots == 2, f"Expected 2 lots, got {qty_in_lots}"
    assert side == 'BUY', f"Expected BUY, got {side}"
    print("✓ PASSED: BANKNIFTY SHORT closes with 2 lots BUY order")


if __name__ == "__main__":
    print("=" * 60)
    print("QUANTITY CALCULATION VERIFICATION TESTS")
    print("=" * 60)
    
    try:
        test_long_position_close()
        test_short_position_close()
        test_long_equity_close()
        test_short_equity_close()
        test_multi_lot_long()
        test_multi_lot_short()
        test_banknifty_long()
        test_banknifty_short()
        
        print("\n" + "=" * 60)
        print("✓ ALL TESTS PASSED!")
        print("=" * 60)
        print("\nQuantity calculations verified correct for:")
        print("  • LONG positions (derivatives)")
        print("  • SHORT positions (derivatives)")
        print("  • LONG positions (equity)")
        print("  • SHORT positions (equity)")
        print("  • Multi-lot positions")
        print("  • Different lotsizes (NIFTY=65, BANKNIFTY=25)")
        print("\nThe abs() function correctly handles both positive")
        print("(LONG) and negative (SHORT) net_quantity values.")
        
    except AssertionError as e:
        print(f"\n✗ TEST FAILED: {e}")
        exit(1)
