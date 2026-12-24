<?php

use MediaWiki\MediaWikiServices;
use MediaWiki\Request\WebRequest;
use MediaWiki\Session\SessionBackend;
use MediaWiki\Session\SessionInfo;
use MediaWiki\Session\SessionProvider;
use MediaWiki\Session\UserInfo;
use Wikimedia\Rdbms\IDBAccessObject;

class SandstormSessionProvider extends SessionProvider {
	public function provideSessionInfo( WebRequest $request ) {
		$tab = $request->getHeader( 'X-Sandstorm-Tab-Id' );
		if ( !$tab ) {
			return null;
		}
		$id = $request->getHeader( 'X-Sandstorm-User-Id' );
		$name = urldecode( $request->getHeader( 'X-Sandstorm-Username' ) ?: 'Anonymous' );
		$permissions = $request->getHeader( 'X-Sandstorm-Permissions' ) ?: '';
		if ( !$id ) {
			$id = 'anonymous-' . substr( $tab, 0, 8 );
			$name .= ' ' . substr( $tab, 0, 8 );
		} else {
			$id = 'logged-in-' . $id;
		}
		$services = MediaWikiServices::getInstance();
		$db = new PDO( 'sqlite:/var/sandstorm-extension.sqlite' );
		$db->exec( 'CREATE TABLE IF NOT EXISTS sandstorm_user (
			user_id VARCHAR PRIMARY KEY, username VARCHAR UNIQUE NOT NULL,
			permissions VARCHAR NOT NULL)' );
		$lookup = $db->prepare( 'SELECT username, permissions FROM sandstorm_user WHERE user_id = ?' );
		$insert = $db->prepare( 'INSERT OR IGNORE INTO sandstorm_user VALUES (?, ?, ?)' );
		// Re-read after insert in case another worker created the mapping first.
		for ( $i = 1; ; $i++ ) {
			if ( $i > 10000 ) {
				throw new RuntimeException( "Cannot allocate a wiki username" );
			}
			$lookup->execute( [ $id ] );
			$row = $lookup->fetch( PDO::FETCH_ASSOC );
			$lookup->closeCursor();
			if ( $row ) {
				break;
			}
			$base = $services->getUserNameUtils()->getCanonical( $name, 'usable' ) ?: 'Wiki user';
			$candidate = mb_strcut( $base, 0, 220 ) . ( $i === 1 ? '' : " $i" );
			$user = $services->getUserFactory()->newFromName( $candidate );
			if ( $user && !$user->isRegistered() ) {
				$insert->execute( [ $id, $candidate, '' ] );
			}
		}
		$info = UserInfo::newFromName( $row['username'], true );
		$user = $info->getUser();
		// MediaWiki autocreates the account after the first request. Check actual
		// membership on later requests, even if the two databases got out of sync.
		if ( $user->isRegistered() ) {
			$groups = $services->getUserGroupManager();
			$wantAdmin = in_array( 'sysop', explode( ',', $permissions ), true );
			$membership = $groups->getUserGroupMemberships( $user, IDBAccessObject::READ_LATEST );
			if ( isset( $membership['sysop'] ) !== $wantAdmin ) {
				if ( $wantAdmin ) {
					$groups->addUserToGroup( $user, 'sysop' );
				} else {
					$groups->removeUserFromGroup( $user, 'sysop' );
				}
				// Bypass the membership cache. A failed change must not issue a
				// session with stale privileges or acknowledge the new permissions.
				$membership = $groups->getUserGroupMemberships( $user, IDBAccessObject::READ_LOCKING );
				if ( isset( $membership['sysop'] ) !== $wantAdmin ) {
					// Rendering a MediaWiki error page would try to start this session again.
					$response = $request->response();
					$response->statusHeader( 503 );
					$response->header( 'Content-Type: text/plain; charset=utf-8' );
					$response->header( 'Cache-Control: no-store' );
					exit( 'Could not synchronize Sandstorm permissions. Please retry.' );
				}
			}
			if ( $permissions !== $row['permissions'] ) {
				$db->prepare( 'UPDATE sandstorm_user SET permissions = ? WHERE user_id = ?' )
					->execute( [ $permissions, $id ] );
			}
		}
		return new SessionInfo( SessionInfo::MAX_PRIORITY, [
			'provider' => $this,
			'id' => $tab,
			// Sandstorm sends the same tab ID on subsequent requests. Store the
			// session data (including form token secrets) without setting a cookie.
			'persisted' => true,
			'userInfo' => $info,
		] );
	}

	public function getVaryHeaders() {
		return [ 'X-Sandstorm-Username', 'X-Sandstorm-User-Id',
			'X-Sandstorm-Permissions', 'X-Sandstorm-Tab-Id' ];
	}

	public function persistsSessionId() { return false; }
	public function canChangeUser() { return false; }
	public function persistSession( SessionBackend $session, WebRequest $request ) {}
	public function unpersistSession( WebRequest $request ) {}
}
