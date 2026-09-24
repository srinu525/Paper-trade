#!/usr/bin/env python3
"""
Normalize product_type values in the database to the canonical display value
(e.g. convert 'CNC', 'CARRYFORWARD', 'MARGIN', etc. to 'DELIVERY').

This script updates orders and trades in-place and merges/normalizes
positions and holdings to avoid uniqueness conflicts.

Run from repository root with the same Python environment used by the app:
    python backend\scripts\normalize_product_types.py

Be sure to backup your DB before running.
"""
import sys
import os
from datetime import datetime

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.orm import sessionmaker
from db import engine, Base
from models import Position, Holding, Order, Trade
from core.constants import product_display
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

Session = sessionmaker(bind=engine)


def normalize_orders_and_trades(session):
    updated_orders = 0
    updated_trades = 0

    orders = session.query(Order).all()
    for o in orders:
        new_pt = product_display(o.product_type)
        if new_pt != (o.product_type or ""):
            logging.info(f"Updating Order {o.oid} product_type {o.product_type} -> {new_pt}")
            o.product_type = new_pt
            updated_orders += 1

    trades = session.query(Trade).all()
    for t in trades:
        new_pt = product_display(t.product_type)
        if new_pt != (t.product_type or ""):
            logging.info(f"Updating Trade {t.id} product_type {t.product_type} -> {new_pt}")
            t.product_type = new_pt
            updated_trades += 1

    session.commit()
    logging.info(f"Orders updated: {updated_orders}, Trades updated: {updated_trades}")


def merge_positions(session):
    # Aggregate by (user_id, instrument_token, canonical_product)
    positions = session.query(Position).all()
    groups = {}
    for p in positions:
        new_pt = product_display(p.product_type)
        key = (p.user_id, p.instrument_token, new_pt)
        if key not in groups:
            groups[key] = {
                'user_id': p.user_id,
                'instrument_token': p.instrument_token,
                'symbol': p.symbol,
                'exch_seg': p.exch_seg,
                'instrumenttype': p.instrumenttype,
                'product_type': new_pt,
                'net_quantity': 0,
                'invested_sum': 0.0,
                'abs_qty_weighted_price': 0.0,
                'unrealized_pnl': 0.0,
                'created_at': p.created_at,
                'updated_at': p.updated_at,
            }
        g = groups[key]
        # accumulate net quantity and invested
        g['net_quantity'] += p.net_quantity
        g['invested_sum'] += (p.invested or 0.0)
        # for average price weighting, use abs(net_quantity)
        try:
            g['abs_qty_weighted_price'] += abs(p.net_quantity) * (p.avg_price or 0.0)
        except Exception:
            pass
        g['unrealized_pnl'] += (p.unrealized_pnl or 0.0)
        if p.created_at and p.created_at < g['created_at']:
            g['created_at'] = p.created_at
        if p.updated_at and p.updated_at > g['updated_at']:
            g['updated_at'] = p.updated_at

    # Remove all existing positions and recreate aggregated ones
    session.query(Position).delete()
    session.commit()

    created = 0
    for k, g in groups.items():
        net_q = g['net_quantity']
        if net_q == 0:
            continue
        abs_qty_total = 0
        # compute average price from weighted sum if possible
        # avoid division by zero
        try:
            # if abs_qty_weighted_price was accumulated, divide by sum of abs quantities
            # we recompute abs sum by summing absolute net quantities for entries; we approximated
            # by using invested_sum/avg_price when possible; fall back to invested/net_q if needed
            avg_price = 0.0
            if g['abs_qty_weighted_price']:
                # we don't have exact total abs quantity; approximate using invested and net
                # fallback: avg_price = invested_sum / abs(net_quantity) if invest consistent
                avg_price = g['abs_qty_weighted_price'] / (abs(g['net_quantity']) if abs(g['net_quantity']) != 0 else 1)
            else:
                avg_price = (g['invested_sum'] / g['net_quantity']) if g['net_quantity'] != 0 else 0.0
        except Exception:
            avg_price = 0.0

        invested = net_q * avg_price

        pos = Position(
            user_id=g['user_id'],
            instrument_token=g['instrument_token'],
            symbol=g['symbol'],
            exch_seg=g['exch_seg'],
            instrumenttype=g['instrumenttype'] or '',
            product_type=g['product_type'],
            net_quantity=net_q,
            avg_price=avg_price,
            invested=invested,
            unrealized_pnl=g['unrealized_pnl'] or 0.0,
            target=3.0,
            created_at=g['created_at'] or datetime.utcnow(),
            updated_at=g['updated_at'] or datetime.utcnow(),
        )
        session.add(pos)
        created += 1

    session.commit()
    logging.info(f"Recreated {created} aggregated positions (skipped zero-quantity groups)")


def merge_holdings(session):
    holdings = session.query(Holding).all()
    groups = {}
    for h in holdings:
        new_pt = product_display(h.product_type)
        key = (h.user_id, h.instrument_token, new_pt)
        if key not in groups:
            groups[key] = {
                'user_id': h.user_id,
                'instrument_token': h.instrument_token,
                'symbol': h.symbol,
                'exch_seg': h.exch_seg,
                'instrumenttype': h.instrumenttype,
                'product_type': new_pt,
                'quantity': 0,
                'invested_sum': 0.0,
                'realized_pnl': 0.0,
                'current_value': 0.0,
                'created_at': h.created_at,
                'updated_at': h.updated_at,
            }
        g = groups[key]
        g['quantity'] += h.quantity
        g['invested_sum'] += (h.invested or 0.0)
        g['realized_pnl'] += (h.realized_pnl or 0.0)
        g['current_value'] += (h.current_value or 0.0)
        if h.created_at and h.created_at < g['created_at']:
            g['created_at'] = h.created_at
        if h.updated_at and h.updated_at > g['updated_at']:
            g['updated_at'] = h.updated_at

    # Delete existing holdings and recreate aggregated ones
    session.query(Holding).delete()
    session.commit()

    created = 0
    for k, g in groups.items():
        if g['quantity'] == 0:
            continue
        avg_price = (g['invested_sum'] / g['quantity']) if g['quantity'] else 0.0
        holding = Holding(
            user_id=g['user_id'],
            instrument_token=g['instrument_token'],
            symbol=g['symbol'],
            exch_seg=g['exch_seg'],
            instrumenttype=g['instrumenttype'] or '',
            product_type=g['product_type'],
            quantity=g['quantity'],
            avg_price=avg_price,
            invested=g['invested_sum'],
            current_value=g['current_value'],
            realized_pnl=g['realized_pnl'],
            created_at=g['created_at'] or datetime.utcnow(),
            updated_at=g['updated_at'] or datetime.utcnow(),
        )
        session.add(holding)
        created += 1

    session.commit()
    logging.info(f"Recreated {created} aggregated holdings (skipped zero-quantity groups)")


def main():
    session = Session()
    try:
        logging.info("Normalizing orders and trades product_type values...")
        normalize_orders_and_trades(session)

        logging.info("Merging and normalizing positions...")
        merge_positions(session)

        logging.info("Merging and normalizing holdings...")
        merge_holdings(session)

        logging.info("Normalization complete")
    except Exception as e:
        logging.exception("Normalization failed: %s", e)
        session.rollback()
    finally:
        session.close()


if __name__ == '__main__':
    main()
