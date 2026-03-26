from flask import Blueprint, render_template, redirect, url_for, flash, request, abort
from flask_login import login_required, current_user
from app import db
from app.models import User, Friendship, SavingsGoal, check_and_award_achievements

friends = Blueprint('friends', __name__)


@friends.route('/')
@login_required
def index():
    my_friends       = current_user.get_friends()
    pending_received = current_user.received_requests.filter_by(status='pending').all()
    pending_sent     = current_user.sent_requests.filter_by(status='pending').all()
    return render_template('friends/index.html',
                           friends=my_friends,
                           pending_received=pending_received,
                           pending_sent=pending_sent)


@friends.route('/search')
@login_required
def search():
    query   = request.args.get('q', '').strip()
    results = []
    if query:
        results = User.query.filter(
            User.username.ilike(f'%{query}%'),
            User.id != current_user.id
        ).limit(20).all()
    return render_template('friends/search.html', results=results, query=query)


@friends.route('/request/<int:user_id>', methods=['POST'])
@login_required
def send_request(user_id):
    target = User.query.get_or_404(user_id)

    if target.id == current_user.id:
        flash("You can't add yourself.", 'danger')
        return redirect(url_for('friends.search'))

    # Already friends
    if current_user.is_friend_with(target):
        flash(f'You are already friends with {target.username}.', 'info')
        return redirect(url_for('friends.search'))

    # Request already sent
    if current_user.has_sent_request_to(target):
        flash(f'You already sent a request to {target.username}.', 'info')
        return redirect(url_for('friends.search'))

    # Pending request from them — just accept it
    existing = current_user.pending_friend_request_from(target)
    if existing:
        existing.status = 'accepted'
        db.session.commit()
        new_achievements = check_and_award_achievements(current_user)
        for a in new_achievements:
            flash(f'🏆 Achievement unlocked: {a.name}!', 'success')
        flash(f'You are now friends with {target.username}!', 'success')
        return redirect(url_for('friends.index'))

    friendship = Friendship(requester_id=current_user.id, receiver_id=target.id)
    db.session.add(friendship)
    db.session.commit()
    flash(f'Friend request sent to {target.username}.', 'success')
    return redirect(url_for('friends.search'))


@friends.route('/accept/<int:friendship_id>', methods=['POST'])
@login_required
def accept_request(friendship_id):
    friendship = Friendship.query.get_or_404(friendship_id)

    if friendship.receiver_id != current_user.id:
        abort(403)

    friendship.status = 'accepted'
    db.session.commit()

    new_achievements = check_and_award_achievements(current_user)
    for a in new_achievements:
        flash(f'🏆 Achievement unlocked: {a.name}!', 'success')

    flash(f'You are now friends with {friendship.requester.username}!', 'success')
    return redirect(url_for('friends.index'))


@friends.route('/decline/<int:friendship_id>', methods=['POST'])
@login_required
def decline_request(friendship_id):
    friendship = Friendship.query.get_or_404(friendship_id)

    if friendship.receiver_id != current_user.id:
        abort(403)

    friendship.status = 'declined'
    db.session.commit()
    flash('Friend request declined.', 'info')
    return redirect(url_for('friends.index'))


@friends.route('/remove/<int:user_id>', methods=['POST'])
@login_required
def remove_friend(user_id):
    target = User.query.get_or_404(user_id)
    friendship = Friendship.query.filter(
        ((Friendship.requester_id == current_user.id) & (Friendship.receiver_id == target.id) |
         (Friendship.requester_id == target.id) & (Friendship.receiver_id == current_user.id)),
        Friendship.status == 'accepted'
    ).first()

    if not friendship:
        flash('No friendship found.', 'danger')
        return redirect(url_for('friends.index'))

    db.session.delete(friendship)
    db.session.commit()
    flash(f'{target.username} removed from your friends.', 'info')
    return redirect(url_for('friends.index'))


@friends.route('/invite/<int:goal_id>', methods=['GET', 'POST'])
@login_required
def invite_to_goal(goal_id):
    goal = SavingsGoal.query.get_or_404(goal_id)

    if goal.owner_id != current_user.id:
        abort(403)

    if goal.goal_type != 'group':
        flash('Only group goals can have invited members.', 'danger')
        return redirect(url_for('goals.detail', goal_id=goal_id))

    my_friends   = current_user.get_friends()
    non_members  = [f for f in my_friends if f not in goal.members]

    if request.method == 'POST':
        user_id = request.form.get('user_id', type=int)
        invitee = User.query.get_or_404(user_id)

        if invitee not in my_friends:
            flash('You can only invite friends.', 'danger')
        elif invitee in goal.members:
            flash(f'{invitee.username} is already in this goal.', 'info')
        else:
            goal.add_member(invitee)
            db.session.commit()
            flash(f'{invitee.username} added to "{goal.title}"!', 'success')

        return redirect(url_for('friends.invite_to_goal', goal_id=goal_id))

    return render_template('friends/invite.html', goal=goal, non_members=non_members)
