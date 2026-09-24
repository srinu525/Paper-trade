#!/usr/bin/env python3
"""
Script to square off intraday positions and settle delivery positions.
"""

import os
import sys
import argparse
import logging
import asyncio
import time
from datetime import datetime, timezone
from sqlalchemy.orm import sessionmaker
from sqlalchemy import func, case
import requests

# Add the backend directory to the path for imports
sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from db import engine, Base
from models import Holding, Trade, Order, OrderStatus, Position, LTP
from core.constants import is_delivery_product

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# Ensure all tables are created
Base.metadata.create_all(engine)

def square_off_intraday_positions(backend_url="http://localhost:5000", use_avg_price=False):
    """
    Squares off all open intraday positions using LTP from the backend WebSocket cache.
    This is intended to be run at the end of the trading day.
    
    Args:
        backend_url: URL to the backend API (e.g., http://localhost:5000)
        use_avg_price: If True and LTP not available, use position's average price as fallback
    """
    Session = sessionmaker(bind=engine)
    db = Session()

    try:
        # Query intraday positions from the Position table
        intraday_positions = db.query(Position).filter(
            func.lower(Position.product_type) == 'intraday',
            Position.net_quantity != 0
        ).all()

        logging.info(f"Found {len(intraday_positions)} intraday positions to square off")

        for position in intraday_positions:
            # Create opposite market order to square off
            side = 'SELL' if position.net_quantity > 0 else 'BUY'
            quantity = abs(position.net_quantity)

            # Debug: Log position details
            logging.info(f"Processing position: symbol={position.symbol}, token={position.instrument_token}, exch_seg={position.exch_seg}")

            price = None

            # Strategy 1: Try to get LTP from the backend API (same source as frontend WebSocket)
            try:
                api_url = f"{backend_url}/ltp"
                params = {
                    "exch_seg": position.exch_seg,
                    "token": position.instrument_token
                }
                response = requests.get(api_url, params=params, timeout=5)
                if response.status_code == 200:
                    data = response.json()
                    if data.get("ok"):
                        price = data.get("ltp")
                        logging.info(f"Got LTP from API: {price} for {position.symbol}")
                    else:
                        logging.warning(f"API returned error: {data.get('error')}")
                else:
                    logging.warning(f"API request failed with status {response.status_code}")
            except Exception as e:
                logging.warning(f"Error calling LTP API: {e}")
            
            # Strategy 2: Use average price if LTP not available and enabled
            if price is None and use_avg_price:
                price = position.avg_price
                logging.info(f"Using position average price as fallback: {price}")
            
            # If still no price, skip this position
            if price is None:
                logging.error(f"LTP not available for {position.symbol}, skipping square-off")
                logging.error(f"  Make sure the backend is running and has subscribed to this token.")
                continue

            price = abs(price)  # Ensure positive price
            logging.info(f"Using LTP price: {price} for {position.symbol}")

            # Create internal order (similar to place_order endpoint)
            order = Order(
                user_id=position.user_id,
                instrument_token=position.instrument_token,
                symbol=position.symbol,
                exch_seg=position.exch_seg,
                instrumenttype=position.instrumenttype,
                product_type=position.product_type,
                quantity=quantity,
                order_type='MARKET',
                side=side,
                price=price,
                status=OrderStatus.completed,  # Mark as completed immediately
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )
            db.add(order)
            db.commit()
            db.refresh(order)

            # Create corresponding trade
            trade = Trade(
                user_id=position.user_id,
                order_id=order.oid,
                instrument_token=position.instrument_token,
                symbol=position.symbol,
                exch_seg=position.exch_seg,
                instrumenttype=position.instrumenttype,
                product_type=position.product_type,
                quantity=quantity,
                order_type='MARKET',
                side=side,
                price=price,
                invested=quantity * price,
                created_at=datetime.now(timezone.utc)
            )
            db.add(trade)
            db.commit()

            # Remove the position after squaring off
            db.delete(position)
            db.commit()

            # Note: Not broadcasting trade event here to avoid disrupting frontend WebSocket subscriptions
            # Frontend will naturally see the position removed when it next refreshes positions

            logging.info(f"Squared off position for {position.symbol}: {side} {quantity} at {price}")

        logging.info(f"Squared off {len(intraday_positions)} intraday positions.")

    except Exception as e:
        logging.error(f"Error squaring off intraday positions: {e}")
        db.rollback()
    finally:
        db.close()

def list_intraday_positions():
    """
    Lists all intraday positions from the positions table.
    """
    Session = sessionmaker(bind=engine)
    db = Session()

    try:
        # First list all positions to debug
        all_positions = db.query(Position).all()
        logging.info(f"Total positions in table: {len(all_positions)}")
        for pos in all_positions:
            logging.info(f"All Pos - ID: {pos.id}, User: {pos.user_id}, Symbol: {pos.symbol}, Product: {pos.product_type}, Net Qty: {pos.net_quantity}, Avg Price: {pos.avg_price}")

        query = db.query(Position).filter(func.lower(Position.product_type) == 'intraday')
        logging.info(f"Full SQL Query: {query}")
        intraday_positions = query.all()
        logging.info(f"Found {len(intraday_positions)} intraday positions in positions table:")
        for pos in intraday_positions:
            logging.info(f"ID: {pos.id}, User: {pos.user_id}, Symbol: {pos.symbol}, Net Qty: {pos.net_quantity}, Avg Price: {pos.avg_price}")
    except Exception as e:
        logging.error(f"Error listing intraday positions: {e}")
    finally:
        db.close()

def list_delivery_positions():
    """
    Lists all delivery positions from the positions table.
    """
    Session = sessionmaker(bind=engine)
    db = Session()

    try:
        # First list all positions to debug
        all_positions = db.query(Position).all()
        logging.info(f"Total positions in table: {len(all_positions)}")
        for pos in all_positions:
            logging.info(f"All Pos - ID: {pos.id}, User: {pos.user_id}, Symbol: {pos.symbol}, Product: {pos.product_type}, Net Qty: {pos.net_quantity}, Avg Price: {pos.avg_price}")

        # List positions that are delivery-like according to is_delivery_product
        delivery_positions = [p for p in db.query(Position).all() if is_delivery_product(p.product_type)]
        logging.info(f"Found {len(delivery_positions)} delivery positions in positions table:")
        for pos in delivery_positions:
            logging.info(f"ID: {pos.id}, User: {pos.user_id}, Symbol: {pos.symbol}, Product: {pos.product_type}, Net Qty: {pos.net_quantity}, Avg Price: {pos.avg_price}")
    except Exception as e:
        logging.error(f"Error listing delivery positions: {e}")
    finally:
        db.close()

def settle_delivery_positions():
    """
    Settles all delivery positions to holdings.
    This moves positions from the positions table to the holdings table.
    """
    Session = sessionmaker(bind=engine)
    db = Session()
    
    # Track user IDs that need portfolio updates
    affected_users = set()

    try:
        # Get all positions that should be treated as delivery (using is_delivery_product)
        delivery_positions = [p for p in db.query(Position).all() if is_delivery_product(p.product_type) and p.net_quantity != 0]

        logging.info(f"Found {len(delivery_positions)} delivery positions to settle")

        settled_count = 0
        for position in delivery_positions:
            # Debug: Log position details
            logging.info(f"Processing delivery position: symbol={position.symbol}, token={position.instrument_token}, exch_seg={position.exch_seg}, qty={position.net_quantity}")

            try:
                # Track user for portfolio update
                affected_users.add(position.user_id)
                
                # Check if holding already exists for this user/instrument/product
                existing_holding = db.query(Holding).filter(
                    Holding.user_id == position.user_id,
                    Holding.instrument_token == position.instrument_token,
                    Holding.product_type == position.product_type
                ).first()

                if existing_holding:
                    # Merge with existing holding (add quantities and recalculate average price)
                    abs_qty = abs(position.net_quantity)
                    total_quantity = existing_holding.quantity + abs_qty
                    total_invested = existing_holding.invested + (abs_qty * position.avg_price)
                    avg_price = total_invested / total_quantity if total_quantity != 0 else 0

                    existing_holding.quantity = total_quantity
                    existing_holding.avg_price = avg_price
                    existing_holding.invested = total_invested
                    existing_holding.current_value = total_invested  # Reset current value to invested
                    
                    # Copy trailing parameters from position (if position has them and holding doesn't)
                    if position.activation_point is not None and existing_holding.activation_point is None:
                        existing_holding.activation_point = position.activation_point
                        existing_holding.stop_loss_points = position.stop_loss_points
                        existing_holding.break_even_points = position.break_even_points
                        existing_holding.trailing_jump = position.trailing_jump
                        existing_holding.trailing_high = position.trailing_high
                        existing_holding.is_trailing_active = position.is_trailing_active
                    
                    existing_holding.updated_at = datetime.now(timezone.utc)

                    logging.info(f"Merged with existing holding: qty={total_quantity}, avg_price={avg_price}, trailing_params_copied={position.activation_point is not None}")
                else:
                    # Create new holding record
                    abs_qty = abs(position.net_quantity)
                    holding = Holding(
                        user_id=position.user_id,
                        instrument_token=position.instrument_token,
                        symbol=position.symbol,
                        exch_seg=position.exch_seg,
                        instrumenttype=position.instrumenttype,
                        product_type=position.product_type,
                        quantity=abs_qty,
                        avg_price=position.avg_price,
                        invested=abs_qty * position.avg_price,
                        current_value=abs_qty * position.avg_price,
                        realized_pnl=0.0,
                        # Copy trailing parameters from position
                        activation_point=position.activation_point,
                        stop_loss_points=position.stop_loss_points,
                        break_even_points=position.break_even_points,
                        trailing_jump=position.trailing_jump,
                        trailing_high=position.trailing_high,
                        is_trailing_active=position.is_trailing_active,
                        created_at=datetime.now(timezone.utc)
                    )
                    db.add(holding)
                    logging.info(f"Created new holding: qty={abs_qty}, avg_price={position.avg_price}, trailing_params={position.activation_point is not None}")

                # Remove the position (since it's settled)
                db.delete(position)
                db.commit()
                
                settled_count += 1
                logging.info(f"Settled position for {position.symbol}: {position.net_quantity} units at {position.avg_price}")

            except Exception as e:
                logging.error(f"Error settling position {position.symbol}: {e}")
                db.rollback()
                continue

        logging.info(f"Successfully settled {settled_count}/{len(delivery_positions)} delivery positions to holdings.")
        
        # Broadcast portfolio updates to affected users
        if affected_users:
            try:
                from services.smart_stream import manager as smart_stream_manager
                import asyncio
                
                loop = smart_stream_manager._loop
                if loop and loop.is_running():
                    for user_id in affected_users:
                        asyncio.run_coroutine_threadsafe(
                            smart_stream_manager.broadcast_portfolio_update(user_id),
                            loop
                        )
                    logging.info(f"Broadcasted portfolio updates to {len(affected_users)} users")
                else:
                    logging.warning("WebSocket loop not running, portfolio updates not broadcasted")
            except Exception as e:
                logging.error(f"Failed to broadcast portfolio updates: {e}")

    except Exception as e:
        logging.error(f"Error in settle_delivery_positions: {e}")
        db.rollback()
    finally:
        db.close()

async def main():
    parser = argparse.ArgumentParser(description='Square off intraday positions and settle delivery positions.')
    parser.add_argument('--square-off', action='store_true', help='Square off all intraday positions.')
    parser.add_argument('--settle', action='store_true', help='Settle all delivery positions to holdings.')
    parser.add_argument('--list-intraday', action='store_true', help='List all intraday positions from the positions table.')
    parser.add_argument('--list-delivery', action='store_true', help='List all delivery positions from the positions table.')
    parser.add_argument('--backend-url', default='http://localhost:5000', help='Backend URL for LTP API (default: http://localhost:5000)')
    args = parser.parse_args()

    if args.square_off:
        square_off_intraday_positions(backend_url=args.backend_url, use_avg_price=False)
    elif args.settle:
        settle_delivery_positions()
    elif args.list_intraday:
        list_intraday_positions()
    elif args.list_delivery:
        list_delivery_positions()
    else:
        logging.info("No action specified. Use one of:")
        logging.info("  --square-off          : Square off all intraday positions using LTP from WebSocket cache")
        logging.info("  --settle              : Settle all delivery positions to holdings")
        logging.info("  --list-intraday       : List all intraday positions")
        logging.info("  --list-delivery       : List all delivery positions")
        logging.info("  --backend-url URL     : Specify backend URL (default: http://localhost:5000)")

if __name__ == "__main__":
    asyncio.run(main())
