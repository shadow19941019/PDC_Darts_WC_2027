import argparse, os
from app import create_app, db
from app.excel_import import import_matches
from app.models import User

parser=argparse.ArgumentParser(); parser.add_argument('--excel',default='data/PDC_Darts_VB_2027_meccsek.xlsx'); parser.add_argument('--admin',default=os.getenv('ADMIN_USERNAME','admin')); parser.add_argument('--password',default=os.getenv('ADMIN_PASSWORD','change-me'))
args=parser.parse_args(); app=create_app()
with app.app_context():
    user=User.query.filter_by(username=args.admin).first()
    if not user:
        user=User(username=args.admin,is_admin=True); user.set_password(args.password); db.session.add(user); db.session.commit()
    with open(args.excel,'rb') as f: count=import_matches(f)
    print(f'Kész: {count} meccs, admin: {args.admin}')
