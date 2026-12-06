// The online library's Firebase services: loaded only when first needed (so the merge tool and
// local scans don't wait for them), and pointed at the local emulators in an emulator build
// (`vite build --mode emulators`, see scripts/map_merge_firebase.sh), which use a demo project
// that can't reach the real one.
//
// The web config comes from web/.env (kept out of git, see .env.example). Without it the online
// library is simply off.
import type { FirebaseApp } from 'firebase/app';
import type * as AuthSdk from 'firebase/auth';
import type * as StoreSdk from 'firebase/firestore/lite';
import type * as StorageSdk from 'firebase/storage';

export const EMULATORS = import.meta.env.MODE === 'emulators';

const env = import.meta.env;
const CONFIG = EMULATORS
	? {
			apiKey: 'demo-key',
			authDomain: 'localhost',
			projectId: 'demo-cave-mapping',
			storageBucket: 'demo-cave-mapping.appspot.com',
			appId: 'demo'
		}
	: {
			apiKey: env.VITE_FIREBASE_API_KEY,
			authDomain: env.VITE_FIREBASE_AUTH_DOMAIN,
			projectId: env.VITE_FIREBASE_PROJECT_ID,
			storageBucket: env.VITE_FIREBASE_STORAGE_BUCKET,
			messagingSenderId: env.VITE_FIREBASE_MESSAGING_SENDER_ID,
			appId: env.VITE_FIREBASE_APP_ID
		};

export const configured = Boolean(CONFIG.apiKey && CONFIG.projectId && CONFIG.storageBucket);
export const NOT_SET_UP =
	"The online library isn't set up in this copy of the app: web/.env needs the Firebase config (see web/.env.example).";

export type BaseT = {
	app: FirebaseApp;
	auth: AuthSdk.Auth;
	db: StoreSdk.Firestore;
	authSdk: typeof AuthSdk;
	fs: typeof StoreSdk;
};
export type StorageT = { storage: StorageSdk.FirebaseStorage; st: typeof StorageSdk };

let base: Promise<BaseT> | undefined;
let storage: Promise<StorageT> | undefined;

// Sign-in and the scans' documents: what every visitor needs. Auth starts before Firestore, so the
// owner's requests carry their sign-in.
export function firebase(): Promise<BaseT> {
	if (!configured) return Promise.reject(new Error(NOT_SET_UP));
	base ??= (async () => {
		const [{ initializeApp }, authSdk, fs] = await Promise.all([
			import('firebase/app'),
			import('firebase/auth'),
			import('firebase/firestore/lite')
		]);
		const app = initializeApp(CONFIG);
		const auth = authSdk.getAuth(app);
		const db = fs.initializeFirestore(app, { ignoreUndefinedProperties: true });
		// Refusals are expected (is this the owner? a hidden scan?) and handled; don't log them.
		fs.setLogLevel('error');
		if (EMULATORS) {
			authSdk.connectAuthEmulator(auth, 'http://127.0.0.1:9099', { disableWarnings: true });
			fs.connectFirestoreEmulator(db, '127.0.0.1', 8080);
		}
		return { app, auth, db, authSdk, fs };
	})();
	base.catch(() => (base = undefined)); // a failed load (offline) is tried again next time
	return base;
}

// Files: only the owner uploads or deletes; viewers fetch them by their links.
export function fileStore(): Promise<StorageT> {
	storage ??= (async () => {
		const [{ app }, st] = await Promise.all([firebase(), import('firebase/storage')]);
		const store = st.getStorage(app);
		if (EMULATORS) st.connectStorageEmulator(store, '127.0.0.1', 9199);
		return { storage: store, st };
	})();
	storage.catch(() => (storage = undefined));
	return storage;
}

// Firebase's errors, in words for people.
export function fbMessage(err: unknown): string {
	const code = (err as { code?: string })?.code ?? '';
	const known: Record<string, string> = {
		'permission-denied': 'Only the owner can do that (or the scan is hidden).',
		'storage/unauthorized': 'Only the owner can do that.',
		'storage/canceled': 'Cancelled',
		'storage/retry-limit-exceeded': 'The connection kept failing. Check it and try again.',
		'storage/quota-exceeded': 'The storage quota is used up.',
		unavailable: "Can't reach the online library: are you online?",
		'auth/popup-closed-by-user': 'Sign-in was closed before it finished.',
		'auth/cancelled-popup-request': 'Sign-in was closed before it finished.',
		'auth/network-request-failed': "Can't reach Google to sign in: are you online?",
		'auth/unauthorized-domain':
			'Sign-in only works from the website or from http://localhost (not 127.0.0.1).'
	};
	const short = code.replace(/^firestore\//, '');
	if (known[short]) return known[short];
	return err instanceof Error ? err.message : String(err);
}
