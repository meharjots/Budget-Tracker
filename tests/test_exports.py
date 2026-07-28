"""Tests for the CSV and PDF exports and shared helpers."""
import datetime
from decimal import Decimal

from app import db
from app.models import Transaction, Category
from app.helpers import parse_iso_date, format_currency


def test_parse_iso_date_valid():
    assert parse_iso_date('2025-06-01') == datetime.date(2025, 6, 1)


def test_parse_iso_date_invalid_returns_none():
    assert parse_iso_date('not-a-date') is None
    assert parse_iso_date('') is None


def test_format_currency():
    assert format_currency(1234.5) == '£1,234.50'


def test_csv_export_contains_data(app, logged_in_client, test_user):
    with app.app_context():
        cat = Category.query.filter_by(user_id=test_user).first()
        db.session.add(Transaction(
            user_id=test_user, category_id=cat.category_id,
            date=datetime.date(2025, 6, 1), amount=Decimal('25.00'),
            type='expense', note='CSV row'))
        db.session.commit()

    resp = logged_in_client.get('/export/csv')
    assert resp.status_code == 200
    assert 'text/csv' in resp.content_type
    assert b'CSV row' in resp.data


def test_pdf_export_returns_pdf(app, logged_in_client, test_user):
    with app.app_context():
        cat = Category.query.filter_by(user_id=test_user).first()
        db.session.add(Transaction(
            user_id=test_user, category_id=cat.category_id,
            date=datetime.date.today(), amount=Decimal('40.00'),
            type='expense', note='PDF row'))
        db.session.commit()

    resp = logged_in_client.get('/export/pdf')
    assert resp.status_code == 200
    assert resp.content_type == 'application/pdf'
    # A valid PDF file always starts with the %PDF magic bytes
    assert resp.data[:4] == b'%PDF'
