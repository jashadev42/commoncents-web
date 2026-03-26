from flask_wtf import FlaskForm
from wtforms.validators import DataRequired, Email, EqualTo, Length, ValidationError
from wtforms import StringField, PasswordField, SubmitField, BooleanField

try:
    from wtforms import EmailField
except ImportError:
    EmailField = StringField

from app.models import User


class RegistrationForm(FlaskForm):
    username = StringField('Username',        validators=[DataRequired(), Length(min=3, max=64)])
    email    = EmailField('Email',            validators=[DataRequired(), Email()])
    password = PasswordField('Password',      validators=[DataRequired(), Length(min=6)])
    confirm  = PasswordField('Confirm Password', validators=[DataRequired(), EqualTo('password')])
    submit   = SubmitField('Create Account')

    def validate_username(self, field):
        if User.query.filter_by(username=field.data).first():
            raise ValidationError('That username is already taken.')

    def validate_email(self, field):
        if User.query.filter_by(email=field.data).first():
            raise ValidationError('An account with that email already exists.')


class LoginForm(FlaskForm):
    email    = EmailField('Email',    validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired()])
    remember = BooleanField('Remember me')
    submit   = SubmitField('Log In')


# ── Goal forms ────────────────────────────────────────────────────────────────
from wtforms import TextAreaField, FloatField, SelectField, DateField
from wtforms.validators import NumberRange, Optional


class GoalForm(FlaskForm):
    title         = StringField('Goal Title',       validators=[DataRequired(), Length(max=128)])
    description   = TextAreaField('Description',    validators=[Optional(), Length(max=500)])
    target_amount = FloatField('Target Amount ($)', validators=[DataRequired(), NumberRange(min=1)])
    deadline      = DateField('Deadline',           validators=[Optional()], format='%Y-%m-%d')
    goal_type     = SelectField('Goal Type',        choices=[('individual', 'Individual'), ('group', 'Group')])
    submit        = SubmitField('Create Goal')


class ContributionForm(FlaskForm):
    amount = FloatField('Amount ($)',       validators=[DataRequired(), NumberRange(min=0.01)])
    note   = StringField('Note (optional)', validators=[Optional(), Length(max=256)])
    submit = SubmitField('Contribute')


class DepositForm(FlaskForm):
    amount = FloatField('Deposit Amount ($)', validators=[DataRequired(), NumberRange(min=1)])
    submit = SubmitField('Add Funds')
