// Who is signed in (Google, through Firebase), and whether they own the online library. Anyone may
// sign in, but only the owner can publish, edit or see hidden scans: the security rules decide
// that, and the page learns it by trying to read meta/owner, which only the owner may read (so the
// owner's address isn't in the app).
import { EMULATORS, configured, fbMessage, firebase } from '#lib/firebase.ts';

export type UserT = { email: string | null; name: string | null; photo: string | null };

class Account {
	user = $state.raw<UserT | null>(null);
	owner = $state(false);
	ready = $state(false); // the first answer is in: signed in or not
	busy = $state(false);
	error = $state<string | null>(null);
	#started = false;

	// Called by every page that shows sign-in or depends on it; only the first call does anything.
	start() {
		if (this.#started || !configured) {
			if (!configured) this.ready = true;
			return;
		}
		this.#started = true;
		firebase()
			.then(({ auth, authSdk, db, fs }) => {
				if (EMULATORS) {
					// The end-to-end tests sign in as anyone (the auth emulator trusts unsigned tokens).
					(window as unknown as Record<string, unknown>).__testSignIn = (email: string) =>
						authSdk.signInWithCredential(
							auth,
							authSdk.GoogleAuthProvider.credential(
								JSON.stringify({ sub: email, email, email_verified: true })
							)
						);
				}
				authSdk.getRedirectResult(auth).catch((err) => (this.error = fbMessage(err)));
				authSdk.onAuthStateChanged(auth, async (u) => {
					let owner = false;
					if (u) {
						try {
							await fs.getDoc(fs.doc(db, 'meta', 'owner'));
							owner = true;
						} catch {
							owner = false; // permission denied: someone else
						}
					}
					this.user = u ? { email: u.email, name: u.displayName, photo: u.photoURL } : null;
					this.owner = owner;
					this.ready = true;
				});
			})
			.catch((err) => {
				this.#started = false;
				this.error = fbMessage(err);
				this.ready = true;
			});
	}

	async signIn() {
		this.busy = true;
		this.error = null;
		try {
			const { auth, authSdk } = await firebase();
			const provider = new authSdk.GoogleAuthProvider();
			provider.setCustomParameters({ prompt: 'select_account' });
			try {
				await authSdk.signInWithPopup(auth, provider);
			} catch (err) {
				// A blocked popup: go to Google's page instead, and come back signed in.
				if ((err as { code?: string }).code === 'auth/popup-blocked')
					await authSdk.signInWithRedirect(auth, provider);
				else throw err;
			}
		} catch (err) {
			this.error = fbMessage(err);
		} finally {
			this.busy = false;
		}
	}

	async signOut() {
		const { auth, authSdk } = await firebase();
		await authSdk.signOut(auth);
	}
}

export const account = new Account();
