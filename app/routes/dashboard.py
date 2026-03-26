from flask import Blueprint, redirect, url_for, render_template, request, flash
from flask_login import login_required, current_user
from app import db
from app.models import SavingsGoal
from app.forms import DepositForm

dashboard = Blueprint('dashboard', __name__)


@dashboard.route('/')
def index():
    if not current_user.is_authenticated:
        return redirect(url_for('auth.login'))
    return redirect(url_for('dashboard.home'))


@dashboard.route('/dashboard', methods=['GET', 'POST'])
@login_required
def home():
    deposit_form     = DepositForm()
    if deposit_form.validate_on_submit():
        current_user.balance += deposit_form.amount.data
        db.session.commit()
        flash(f'${deposit_form.amount.data:.2f} added to your wallet!', 'success')
        return redirect(url_for('dashboard.home'))

    individual_goals = current_user.goals.filter_by(goal_type='individual').order_by(SavingsGoal.created_at.desc()).all()
    group_goals      = list(current_user.group_goals)
    achievements     = current_user.achievements.order_by('earned_at').all()
    friends          = current_user.get_friends()

    active_goals     = [g for g in individual_goals + group_goals if not g.is_complete]
    completed_goals  = [g for g in individual_goals + group_goals if g.is_complete]
    total_saved      = sum(c.amount for c in current_user.contributions)

    return render_template('dashboard/home.html',
                           individual_goals=individual_goals,
                           group_goals=group_goals,
                           active_goals=active_goals,
                           completed_goals=completed_goals,
                           achievements=achievements,
                           friends=friends,
                           total_saved=total_saved,
                           deposit_form=deposit_form)
