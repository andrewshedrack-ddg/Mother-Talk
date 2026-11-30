from app import create_app, db
from app.models import User
a = create_app()
ctx = a.app_context()
ctx.push()
for username, fullname, role, password in [
    ('admin', 'Admin', 'admin', 'admin123'),
    ('learner', 'Learner', 'learner', 'learner123'),
    ('contributor', 'Contributor', 'contributor', 'contributor123'),
]:
    old = User.query.filter_by(username=username).first()
    if old:
        db.session.delete(old)
        db.session.commit()
    u = User(username=username, full_name=fullname, role=role)
    u.set_password(password)
    db.session.add(u)
    db.session.commit()
    print(username + '-created')
