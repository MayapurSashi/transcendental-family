"""Run with the app stopped, after a verified backup; invalidates all sessions."""
import server, security
if __name__=='__main__':
    security.migrate(server)
    print('MFA encryption migration completed; all sessions revoked.')
