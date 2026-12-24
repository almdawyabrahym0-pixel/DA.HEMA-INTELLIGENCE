# Not the running application

This folder is a Next.js copy of the interface that was written early in the project. It is **not**
built, **not** served, and **not** part of the install path.

The interface that actually runs is `backend/app/web/`: plain HTML, CSS and JavaScript served by the
FastAPI application at `/`, `/login` and `/app`. There is no build step and no Node dependency at
runtime.

Nothing in `START_HERE.txt`, `start.bat` or `docs/INSTALLATION_GUIDE.md` touches this folder. It is
kept only as a reference until the owner decides whether to delete it.
