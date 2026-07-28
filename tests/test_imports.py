"""Tests for the CSV import wizard: validation, dedupe, and rollback."""
import datetime
import io
from decimal import Decimal

from app import db
from app.models import Transaction, Category
from app.imports.service import ImportService

HEADER = 'Date,Type,Category,Amount,Note\n'


def test_validation_flags_bad_rows(app, test_user):
    csv_text = HEADER + (
        '2025-06-01,expense,Food,25.00,Lunch\n'      # valid
        'notadate,expense,Food,10.00,Bad date\n'     # error: date
        '2025-06-02,banana,Food,10.00,Bad type\n'    # error: type
        '2025-06-03,expense,Food,-5.00,Negative\n'   # error: amount
    )
    with app.app_context():
        result = ImportService.parse_and_validate(test_user, csv_text)
    s = result['summary']
    assert s['valid'] == 1
    assert s['errors'] == 3


def test_duplicate_detection_against_db(app, test_user):
    with app.app_context():
        cat = Category.query.filter_by(user_id=test_user).first()
        db.session.add(Transaction(
            user_id=test_user, category_id=cat.category_id,
            date=datetime.date(2025, 6, 1), amount=Decimal('25.00'),
            type='expense', note='Lunch'))
        db.session.commit()

        csv_text = HEADER + '2025-06-01,expense,Food,25.00,Lunch\n'
        result = ImportService.parse_and_validate(test_user, csv_text)
    assert result['summary']['duplicates'] == 1
    assert result['summary']['valid'] == 0


def test_duplicate_detection_within_file(app, test_user):
    csv_text = HEADER + (
        '2025-06-01,expense,Food,25.00,Lunch\n'
        '2025-06-01,expense,Food,25.00,Lunch\n'   # same row again
    )
    with app.app_context():
        result = ImportService.parse_and_validate(test_user, csv_text)
    assert result['summary']['valid'] == 1
    assert result['summary']['duplicates'] == 1


def test_commit_imports_valid_rows_only(app, test_user):
    csv_text = HEADER + (
        '2025-06-01,expense,Food,25.00,Lunch\n'    # valid
        'bad,expense,Food,10.00,skip\n'            # error, skipped
    )
    with app.app_context():
        result = ImportService.commit_import(test_user, csv_text)
        assert result['imported'] == 1
        assert result['skipped_errors'] == 1
        assert Transaction.query.filter_by(user_id=test_user).count() == 1


def test_commit_creates_missing_category(app, test_user):
    csv_text = HEADER + '2025-06-01,expense,BrandNewCat,25.00,x\n'
    with app.app_context():
        ImportService.commit_import(test_user, csv_text)
        cat = Category.query.filter_by(user_id=test_user,
                                       name='BrandNewCat').first()
        assert cat is not None


def test_upload_preview_flow(app, logged_in_client, test_user):
    """The upload route returns a preview page with a summary."""
    data = {'file': (io.BytesIO(
        (HEADER + '2025-06-01,expense,Food,25.00,Lunch\n').encode()),
        'import.csv')}
    resp = logged_in_client.post('/import/', data=data,
                                 content_type='multipart/form-data',
                                 follow_redirects=True)
    assert resp.status_code == 200
    assert b'Import preview' in resp.data
    assert b'Will import' in resp.data
