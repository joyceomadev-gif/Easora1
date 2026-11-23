#!/usr/bin/env python3
import argparse
import configparser
import os
import psycopg2
import sys
import time

if __name__ == '__main__':
    arg_parser = argparse.ArgumentParser()
    arg_parser.add_argument('--db_host')
    arg_parser.add_argument('--db_port')
    arg_parser.add_argument('--db_user')
    arg_parser.add_argument('--db_password')
    arg_parser.add_argument('--database', '-d', dest='database')
    arg_parser.add_argument('--timeout', type=int, default=30)

    args, unknown = arg_parser.parse_known_args()

    config_options = {}
    rc_file_path = os.environ.get('ODOO_RC')
    if rc_file_path and os.path.exists(rc_file_path):
        config = configparser.RawConfigParser()
        config.read(rc_file_path)
        if config.has_section('options'):
            config_options = {k: v for k, v in config.items('options')}

    db_host = args.db_host or config_options.get('db_host') or os.environ.get('PGHOST') or os.environ.get('HOST', 'db')
    db_port = args.db_port or config_options.get('db_port') or os.environ.get('PGPORT') or os.environ.get('PORT', '5432')
    db_user = args.db_user or config_options.get('db_user') or os.environ.get('PGUSER') or os.environ.get('USER')
    db_password = args.db_password or config_options.get('db_password') or os.environ.get('PGPASSWORD') or os.environ.get('PASSWORD')
    target_dbs = []
    if args.database:
        target_dbs.append(args.database)
    if os.environ.get('PGDATABASE'):
        target_dbs.append(os.environ.get('PGDATABASE'))
    if os.environ.get('DB_NAME'):
        target_dbs.append(os.environ.get('DB_NAME'))
    if config_options.get('db_name'):
        target_dbs.append(config_options.get('db_name'))
    target_dbs.append('postgres')

    params = {'db_host': db_host, 'db_port': db_port, 'db_user': db_user, 'db_password': db_password}
    missing_params = [k for k, v in params.items() if v is None]
    if missing_params:
        print(f"Missing required database parameters: {', '.join(missing_params)}", file=sys.stderr)
        sys.exit(1)

    start_time = time.time()
    error = None
    connected = False
    while (time.time() - start_time) < args.timeout:
        for db in target_dbs:
            try:
                conn = psycopg2.connect(
                    user=db_user,
                    host=db_host,
                    port=db_port,
                    password=db_password,
                    dbname=db,
                    connect_timeout=3,
                )
                conn.close()
                connected = True
                break
            except psycopg2.OperationalError as e:
                error = e
        if connected:
            break
        time.sleep(1)

    if not connected:
        print(f"Database connection failure: {error}", file=sys.stderr)
        sys.exit(1)
