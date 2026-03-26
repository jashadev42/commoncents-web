from flask import Blueprint, render_template, redirect, url_for, flash, request, abort
from flask_login import login_required, current_user
from app import db
from app.models import SavingsGoal, Contribution, User, check_and_award_achievements
from app.forms import GoalForm, ContributionForm, DepositForm

goals = Blueprint('goals', __name__)


@goals.route('/')
@login_required
def index():
    filter_type   = request.args.get('type',   'all')    # all | individual | group
    filter_status = request.args.get('status', 'active') # active | complete | all

    my_goals     = list(current_user.goals.all())
    joined_goals = [g for g in current_user.group_goals if g.owner_id != current_user.id]
    all_goals    = my_goals + joined_goals

    if filter_type == 'individual':
        all_goals = [g for g in all_goals if g.goal_type == 'individual']
    elif filter_type == 'group':
        all_goals = [g for g in all_goals if g.goal_type == 'group']

    if filter_status == 'active':
        all_goals = [g for g in all_goals if not g.is_complete]
    elif filter_status == 'complete':
        all_goals = [g for g in all_goals if g.is_complete]

    return render_template('goals/index.html',
                           goals=all_goals,
                           filter_type=filter_type,
                           filter_status=filter_status)


@goals.route('/create', methods=['GET', 'POST'])
@login_required
def create():
    form = GoalForm()
    if form.validate_on_submit():
        goal = SavingsGoal(
            owner_id      = current_user.id,
            title         = form.title.data,
            description   = form.description.data,
            target_amount = form.target_amount.data,
            deadline      = form.deadline.data,
            goal_type     = form.goal_type.data,
        )
        goal.members.append(current_user)
        db.session.add(goal)
        db.session.commit()

        new_achievements = check_and_award_achievements(current_user)
        for a in new_achievements:
            flash(f'🏆 Achievement unlocked: {a.name}!', 'success')

        flash(f'Goal "{goal.title}" created!', 'success')
        return redirect(url_for('goals.detail', goal_id=goal.id))

    return render_template('goals/create.html', form=form)


@goals.route('/<int:goal_id>')
@login_required
def detail(goal_id):
    goal = SavingsGoal.query.get_or_404(goal_id)

    # Only members or owner can view
    if current_user not in goal.members and goal.owner_id != current_user.id:
        abort(403)

    contribution_form = ContributionForm()
    contributions     = goal.contributions.order_by(Contribution.created_at.desc()).all()

    # Per-member totals for group goals
    member_totals = {}
    if goal.goal_type == 'group':
        for member in goal.members:
            total = sum(c.amount for c in contributions if c.user_id == member.id)
            member_totals[member.id] = total

    return render_template('goals/detail.html',
                           goal=goal,
                           contribution_form=contribution_form,
                           contributions=contributions,
                           member_totals=member_totals)


@goals.route('/<int:goal_id>/contribute', methods=['POST'])
@login_required
def contribute(goal_id):
    goal = SavingsGoal.query.get_or_404(goal_id)

    if current_user not in goal.members and goal.owner_id != current_user.id:
        abort(403)

    if goal.is_complete:
        flash('This goal is already complete.', 'info')
        return redirect(url_for('goals.detail', goal_id=goal_id))

    form = ContributionForm()
    if form.validate_on_submit():
        amount = form.amount.data

        if amount > current_user.balance:
            flash(f'Insufficient balance. Your balance is ${current_user.balance:.2f}.', 'danger')
            return redirect(url_for('goals.detail', goal_id=goal_id))

        # Deduct from wallet
        current_user.balance -= amount

        # Add contribution
        contribution = Contribution(
            user_id = current_user.id,
            goal_id = goal.id,
            amount  = amount,
            note    = form.note.data or '',
        )
        db.session.add(contribution)

        # Update goal total
        goal.current_amount += amount
        if goal.current_amount >= goal.target_amount:
            goal.is_complete = True
            flash(f'🎉 Goal "{goal.title}" is complete!', 'success')

        db.session.commit()

        new_achievements = check_and_award_achievements(current_user)
        for a in new_achievements:
            flash(f'🏆 Achievement unlocked: {a.name}!', 'success')

        flash(f'Contributed ${amount:.2f} to "{goal.title}".', 'success')

    return redirect(url_for('goals.detail', goal_id=goal_id))


@goals.route('/<int:goal_id>/delete', methods=['POST'])
@login_required
def delete(goal_id):
    goal = SavingsGoal.query.get_or_404(goal_id)
    if goal.owner_id != current_user.id:
        abort(403)

    # Refund contributions back to each member's balance
    for c in goal.contributions:
        contributor = User.query.get(c.user_id)
        if contributor:
            contributor.balance += c.amount

    db.session.delete(goal)
    db.session.commit()
    flash(f'Goal "{goal.title}" deleted and contributions refunded.', 'info')
    return redirect(url_for('goals.index'))


@goals.route('/deposit', methods=['GET', 'POST'])
@login_required
def deposit():
    form = DepositForm()
    if form.validate_on_submit():
        current_user.balance += form.amount.data
        db.session.commit()
        flash(f'${form.amount.data:.2f} added to your wallet!', 'success')
        return redirect(url_for('dashboard.home'))
    return render_template('goals/deposit.html', form=form)
