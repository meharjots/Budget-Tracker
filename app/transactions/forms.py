from flask_wtf import FlaskForm
from wtforms import DecimalField, DateField, SelectField, TextAreaField, SubmitField
from wtforms.validators import DataRequired, NumberRange


class TransactionForm(FlaskForm):
    """
    SelectField for 'type' uses static choices (income / expense).
    SelectField for 'category' uses dynamic choices — populated in the
    route function using the current user's active categories.

    coerce=int on the category field means the submitted value (a string
    from the HTML form) is automatically converted to an integer before
    validation and before being stored on form.category.data.
    """
    date     = DateField('Date',   validators=[DataRequired()])
    type     = SelectField('Type', choices=[('expense', 'Expense'),
                                            ('income',  'Income')],
                           validators=[DataRequired()])
    amount   = DecimalField('Amount (£)', places=2,
                            validators=[DataRequired(),
                                        NumberRange(min=0.01,
                                                    message='Amount must be greater than zero.')])
    category = SelectField('Category', coerce=int)
    note     = TextAreaField('Note (optional)')
    submit   = SubmitField('Save Transaction')
