from app import create_app

# create_app() is the "application factory".  It builds the Flask app,
# attaches all extensions, and registers all blueprints.
app = create_app()

if __name__ == '__main__':
    # debug=True → auto-reloads when you save a file; never use in production
    app.run(debug=True)
