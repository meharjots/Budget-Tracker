from flask_wtf import FlaskForm
from wtforms import StringField, SelectField, SubmitField, DecimalField
from wtforms.validators import DataRequired, Length, Optional, NumberRange


class CategoryForm(FlaskForm):
    name   = StringField('Category Name',
                         validators=[DataRequired(),
                                     Length(max=50,
                                            message='Name must be 50 characters or fewer.')])
    type   = SelectField('Type',
                         choices=[('expense', 'Expense'), ('income', 'Income')],
                         validators=[DataRequired()])
    # Optional() means the field can be left blank.  If a value IS given,
    # NumberRange enforces it is zero or positive.
    monthly_budget = DecimalField('Monthly Budget (£) — optional',
                                  places=2,
                                  validators=[Optional(),
                                              NumberRange(min=0,
                                                          message='Budget cannot be negative.')])
    submit = SubmitField('Save Category')
