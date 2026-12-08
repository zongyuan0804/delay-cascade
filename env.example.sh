# Copy to env.sh (git-ignored), fill in, then `source env.sh` before the stream, the dashboard, Atlas scripts or `claude`.
# Never commit env.sh. .mcp.json reads MDB_URI from the environment.
export MDB_URI="<your MongoDB Atlas connection string>"
export MDB_DB="delay_cascade"
