from flask_wtf import FlaskForm
from wtforms import DecimalField, SelectField, IntegerField, TextAreaField, SubmitField
from wtforms.validators import DataRequired, NumberRange


class RecurringForm(FlaskForm):
    """
    Form for creating a recurring monthly template.

    day_of_month is limited to 1–28 so the chosen day exists in EVERY month
    (February has only 28 days).  This is enforced both here (NumberRange)
    and in the model default, a belt-and-braces approach.
    """
    type     = SelectField('Type', choices=[('expense', 'Expense'),
                                            ('income',  'Income')],
                           validators=[DataRequired()])
    amount   = DecimalField('Amount (£)', places=2,
                            validators=[DataRequired(),
                                        NumberRange(min=0.01,
                                                    message='Amount must be greater than zero.')])
    category = SelectField('Category', coerce=int)
    day_of_month = IntegerField('Day of month (1–28)',
                                validators=[DataRequired(),
                                            NumberRange(min=1, max=28,
                                                        message='Pick a day between 1 and 28.')])
    note     = TextAreaField('Note (optional)')
    submit   = SubmitField('Save Template')
