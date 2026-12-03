import {
  createContext,
  useCallback,
  useContext,
  useRef,
  useState,
  useEffect,
} from 'react';
import { onAuthChange, syncWithBackend } from '../services/authService';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [sesionBackend, setSesionBackend] = useState(null);
  const [loading, setLoading] = useState(true);
  const registroEnCurso = useRef(false);
  const version = useRef(0);

  // Sincroniza el usuario de Firebase con la sesión (cookie) de Flask.
  // Deduplica llamadas concurrentes: onAuthStateChanged y el login manual
  // pueden dispararse al mismo tiempo y provocar altas duplicadas/integrity errors.
  const sincronizar = useCallback(async (firebaseUser, forzarToken = false) => {
    if (!firebaseUser) return null;
    const resultado = await syncWithBackend(await firebaseUser.getIdToken(forzarToken));
    setSesionBackend({ uid: firebaseUser.uid, usuario: resultado.usuario });
    return resultado;
  }, []);

  const iniciarRegistro = useCallback(() => {
    registroEnCurso.current = true;
    version.current++;
    setUser(null);
    setSesionBackend(null);
    setLoading(false);
  }, []);

  const finalizarRegistro = useCallback(() => {
    registroEnCurso.current = false;
  }, []);

  useEffect(() => {
    const unsubscribe = onAuthChange(async (firebaseUser) => {
      const actual = ++version.current;
      if (registroEnCurso.current) return;
      setLoading(true);
      setUser(firebaseUser);
      if (!firebaseUser) setSesionBackend(null);
      if (firebaseUser) {
        try {
          const token = await firebaseUser.getIdToken();
          if (actual !== version.current || registroEnCurso.current) return;
          const resultado = await syncWithBackend(token);
          if (actual === version.current && !registroEnCurso.current) {
            setSesionBackend({ uid: firebaseUser.uid, usuario: resultado.usuario });
          }
        } catch (error) {
          // Si el backend no responde, el usuario sigue autenticado en Firebase
          // y CatalogoProvider reintentará crear la sesión (cookie) más adelante.
          console.error('Error syncing with backend:', error);
        }
      }
      if (actual === version.current) setLoading(false);
    });

    return () => { version.current++; unsubscribe(); };
  }, []);

  // Permite a Login/Registro marcar la sesión como activa en cuanto Firebase
  // confirma el acceso, evitando el rebote a /login por una condición de carrera.
  const marcarAutenticado = useCallback((firebaseUser, usuarioBackend) => {
    registroEnCurso.current = false;
    version.current++;
    if (firebaseUser) setUser(firebaseUser);
    if (firebaseUser && usuarioBackend) {
      setSesionBackend({ uid: firebaseUser.uid, usuario: usuarioBackend });
    }
    setLoading(false);
  }, []);

  return (
    <AuthContext.Provider value={{
      user, loading,
      usuario: user && sesionBackend?.uid === user.uid ? sesionBackend.usuario : null,
      sincronizar, marcarAutenticado, iniciarRegistro, finalizarRegistro,
    }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within AuthProvider');
  }
  return context;
}
