# tests/test_user_model.py
from db.create import db
from db.models.admin.user import User

def test_create_user():
    # Create tables for this test only
    db.create_all()

    with db.session_scope() as session:
        user = User(username="mercy_ndiritu", email="mercy@example.com")
        session.add(user)
        session.commit()

        fetched_user = session.query(User).filter_by(username="mercy_ndiritu").first()
        assert fetched_user.email == "mercy@example.com"
