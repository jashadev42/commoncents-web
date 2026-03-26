from datetime import datetime, date
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from app import db, login_manager


# ─── Association table: many-to-many between users and group goals ───────────
goal_members = db.Table(
    'goal_members',
    db.Column('user_id', db.Integer, db.ForeignKey('user.id'), primary_key=True),
    db.Column('goal_id', db.Integer, db.ForeignKey('savings_goal.id'), primary_key=True)
)


# ─── User ────────────────────────────────────────────────────────────────────
class User(UserMixin, db.Model):
    __tablename__ = 'user'

    id              = db.Column(db.Integer, primary_key=True)
    username        = db.Column(db.String(64),  unique=True, nullable=False)
    email           = db.Column(db.String(120), unique=True, nullable=False)
    password_hash   = db.Column(db.String(256), nullable=False)
    balance         = db.Column(db.Float, default=0.0)   # simulated wallet balance
    points          = db.Column(db.Integer, default=0)   # achievement points
    created_at      = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationships
    goals           = db.relationship('SavingsGoal', backref='owner', lazy='dynamic',
                                      foreign_keys='SavingsGoal.owner_id')
    contributions   = db.relationship('Contribution', backref='user', lazy='dynamic')
    achievements    = db.relationship('Achievement', backref='user', lazy='dynamic')

    # Friendships where this user sent the request
    sent_requests   = db.relationship('Friendship', backref='requester', lazy='dynamic',
                                      foreign_keys='Friendship.requester_id')
    # Friendships where this user received the request
    received_requests = db.relationship('Friendship', backref='receiver', lazy='dynamic',
                                        foreign_keys='Friendship.receiver_id')

    # ── Auth helpers ──────────────────────────────────────────────────────────
    def set_password(self, password):
        self.password_hash = generate_password_hash(password, method='pbkdf2:sha256')

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    # ── Friend helpers ────────────────────────────────────────────────────────
    def get_friends(self):
        """Return list of User objects who are confirmed friends."""
        accepted_sent     = Friendship.query.filter_by(requester_id=self.id, status='accepted').all()
        accepted_received = Friendship.query.filter_by(receiver_id=self.id,  status='accepted').all()
        friends = []
        for f in accepted_sent:
            friends.append(User.query.get(f.receiver_id))
        for f in accepted_received:
            friends.append(User.query.get(f.requester_id))
        return friends

    def is_friend_with(self, other_user):
        friendship = Friendship.query.filter(
            ((Friendship.requester_id == self.id) & (Friendship.receiver_id == other_user.id) |
             (Friendship.requester_id == other_user.id) & (Friendship.receiver_id == self.id)),
            Friendship.status == 'accepted'
        ).first()
        return friendship is not None

    def pending_friend_request_from(self, other_user):
        return Friendship.query.filter_by(
            requester_id=other_user.id,
            receiver_id=self.id,
            status='pending'
        ).first()

    def has_sent_request_to(self, other_user):
        return Friendship.query.filter_by(
            requester_id=self.id,
            receiver_id=other_user.id,
            status='pending'
        ).first()

    def __repr__(self):
        return f'<User {self.username}>'


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# ─── SavingsGoal ─────────────────────────────────────────────────────────────
class SavingsGoal(db.Model):
    __tablename__ = 'savings_goal'

    GOAL_TYPES = ('individual', 'group')

    id             = db.Column(db.Integer, primary_key=True)
    owner_id       = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title          = db.Column(db.String(128), nullable=False)
    description    = db.Column(db.Text, default='')
    target_amount  = db.Column(db.Float, nullable=False)
    current_amount = db.Column(db.Float, default=0.0)
    deadline       = db.Column(db.Date, nullable=True)
    goal_type      = db.Column(db.String(16), default='individual')   # 'individual' | 'group'
    is_complete    = db.Column(db.Boolean, default=False)
    created_at     = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationships
    contributions  = db.relationship('Contribution', backref='goal', lazy='dynamic',
                                     cascade='all, delete-orphan')
    members        = db.relationship('User', secondary=goal_members, backref='group_goals',
                                     lazy='subquery')

    # ── Computed properties ───────────────────────────────────────────────────
    @property
    def progress_pct(self):
        """Percentage of goal reached (0-100)."""
        if self.target_amount <= 0:
            return 0
        return min(int((self.current_amount / self.target_amount) * 100), 100)

    @property
    def amount_remaining(self):
        return max(self.target_amount - self.current_amount, 0)

    @property
    def is_overdue(self):
        if self.deadline and not self.is_complete:
            return date.today() > self.deadline
        return False

    @property
    def days_left(self):
        if self.deadline:
            delta = self.deadline - date.today()
            return delta.days
        return None

    def add_member(self, user):
        if user not in self.members:
            self.members.append(user)

    def remove_member(self, user):
        if user in self.members:
            self.members.remove(user)

    def __repr__(self):
        return f'<SavingsGoal {self.title} ({self.goal_type})>'


# ─── Contribution ─────────────────────────────────────────────────────────────
class Contribution(db.Model):
    __tablename__ = 'contribution'

    id         = db.Column(db.Integer, primary_key=True)
    user_id    = db.Column(db.Integer, db.ForeignKey('user.id'),          nullable=False)
    goal_id    = db.Column(db.Integer, db.ForeignKey('savings_goal.id'),  nullable=False)
    amount     = db.Column(db.Float,   nullable=False)
    note       = db.Column(db.String(256), default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<Contribution ${self.amount} by user {self.user_id} to goal {self.goal_id}>'


# ─── Friendship ───────────────────────────────────────────────────────────────
class Friendship(db.Model):
    __tablename__ = 'friendship'

    STATUSES = ('pending', 'accepted', 'declined')

    id           = db.Column(db.Integer, primary_key=True)
    requester_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    receiver_id  = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    status       = db.Column(db.String(16), default='pending')   # pending | accepted | declined
    created_at   = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<Friendship {self.requester_id} -> {self.receiver_id} [{self.status}]>'


# ─── Achievement ──────────────────────────────────────────────────────────────
class Achievement(db.Model):
    __tablename__ = 'achievement'

    id          = db.Column(db.Integer, primary_key=True)
    user_id     = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    name        = db.Column(db.String(128), nullable=False)
    description = db.Column(db.String(256), default='')
    icon        = db.Column(db.String(64),  default='star')
    earned_at   = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<Achievement {self.name} for user {self.user_id}>'


# ─── Achievement definitions ──────────────────────────────────────────────────
ACHIEVEMENT_DEFINITIONS = [
    {
        'key':         'first_goal',
        'name':        'Goal Setter',
        'description': 'Created your first savings goal.',
        'icon':        'flag',
        'points':      10,
        'check':       lambda user: user.goals.count() >= 1,
    },
    {
        'key':         'first_contribution',
        'name':        'First Deposit',
        'description': 'Made your first contribution to a goal.',
        'icon':        'coin',
        'points':      10,
        'check':       lambda user: user.contributions.count() >= 1,
    },
    {
        'key':         'goal_complete',
        'name':        'Goal Crusher',
        'description': 'Completed a savings goal.',
        'icon':        'trophy',
        'points':      25,
        'check':       lambda user: user.goals.filter_by(is_complete=True).count() >= 1,
    },
    {
        'key':         'group_goal',
        'name':        'Team Player',
        'description': 'Joined or created a group savings goal.',
        'icon':        'people',
        'points':      15,
        'check':       lambda user: len(user.group_goals) >= 1,
    },
    {
        'key':         'five_friends',
        'name':        'Social Saver',
        'description': 'Made 5 friends on CommonCents.',
        'icon':        'handshake',
        'points':      20,
        'check':       lambda user: len(user.get_friends()) >= 5,
    },
    {
        'key':         'saved_100',
        'name':        'Century Club',
        'description': 'Contributed $100 or more in total.',
        'icon':        'hundred',
        'points':      20,
        'check':       lambda user: sum(c.amount for c in user.contributions) >= 100,
    },
    {
        'key':         'saved_500',
        'name':        'High Roller',
        'description': 'Contributed $500 or more in total.',
        'icon':        'money-bag',
        'points':      50,
        'check':       lambda user: sum(c.amount for c in user.contributions) >= 500,
    },
]


def check_and_award_achievements(user):
    """
    Call this after any action that might unlock an achievement.
    Checks all definitions and awards any that are not already earned.
    Returns a list of newly awarded Achievement objects.
    """
    earned_names  = {a.name for a in user.achievements}
    newly_awarded = []

    for defn in ACHIEVEMENT_DEFINITIONS:
        if defn['name'] in earned_names:
            continue
        try:
            if defn['check'](user):
                achievement = Achievement(
                    user_id     = user.id,
                    name        = defn['name'],
                    description = defn['description'],
                    icon        = defn['icon'],
                )
                db.session.add(achievement)
                user.points += defn['points']
                newly_awarded.append(achievement)
        except Exception:
            pass  # Never let a broken check crash a contribution

    if newly_awarded:
        db.session.commit()

    return newly_awarded
