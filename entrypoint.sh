#!/bin/bash

echo "Waiting for database..."
while ! nc -z $POSTGRES_HOST $POSTGRES_PORT; do
    sleep 1
done

echo "Database ready"
python manage.py migrate
python manage.py collectstatic --noinput
exec "$@"
