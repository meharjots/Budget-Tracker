from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileRequired, FileAllowed
from wtforms import SubmitField


class ImportUploadForm(FlaskForm):
    """
    Upload form for the import wizard.

    FileAllowed restricts the picker to .csv; FileRequired stops an empty
    submission.  The CSRF token is included automatically by FlaskForm.
    """
    file = FileField('CSV file',
                     validators=[FileRequired(message='Please choose a CSV file.'),
                                 FileAllowed(['csv'], 'CSV files only.')])
    submit = SubmitField('Preview import')
