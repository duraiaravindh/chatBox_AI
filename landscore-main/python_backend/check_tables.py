import psycopg2
import sys

try:
    conn = psycopg2.connect('dbname=chatbox user=postgres password=root host=localhost port=5432')
    cur = conn.cursor()
    
    # Check what tables exist
    cur.execute("""
        SELECT table_schema, table_name 
        FROM information_schema.tables 
        WHERE table_schema NOT IN ('pg_catalog', 'information_schema')
        ORDER BY table_schema, table_name
    """)
    
    tables = cur.fetchall()
    
    if tables:
        print("\n✅ Tables found in chatbox database:")
        for schema, table in tables:
            print(f"   {schema}.{table}")
    else:
        print("\n❌ NO TABLES FOUND in chatbox database!")
        print("\nThe database is empty. Required tables:")
        print("   - non_spatial.property_details")
        print("   - spatial.parcels")
        print("   - spatial.waterbodies")
        print("\nPlease run the database initialization script or import sample data.")
        sys.exit(1)
    
    cur.close()
    conn.close()
    print("\n✅ Database connection successful!")
    
except Exception as e:
    print(f"\n❌ Error connecting to database: {e}")
    sys.exit(1)
