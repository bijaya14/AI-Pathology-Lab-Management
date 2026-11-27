
from backend.db import get_db_connection

try:

    # Get database connection
    conn = get_db_connection()

    print("MySQL Connected Successfully!")

    # Create cursor
    cursor = conn.cursor()

    # Execute query
    cursor.execute("SHOW TABLES")

    # Fetch records
    tables = cursor.fetchall()

    print("\nDatabase Tables:")

    for table in tables:
        print(table[0])

    cursor.close()

except Exception as e:

    print("Error:", e)

finally:

    if 'conn' in locals() and conn.is_connected():

        conn.close()

        print("\nDatabase Connection Closed.")
