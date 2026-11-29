from database import get_connection

try:
    connection = get_connection()

    if connection.is_connected():
        print("KSHETRA Database Connected Successfully!")

    connection.close()

except Exception as e:
    print("Database Connection Failed:", e)