import { useEffect, useId, useLayoutEffect, useState } from 'react';
import { usePageLoading } from '../context/PageLoadingContext';
import { consultarIot } from '../services/iotApi';

export function useIotResource(path) {
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [status, setStatus] = useState(null);
  const [loading, setLoading] = useState(Boolean(path));
  const [revision, setRevision] = useState(0);
  const id = useId();
  const reportarCarga = usePageLoading();

  useLayoutEffect(() => {
    if (!reportarCarga) return undefined;
    reportarCarga(id, loading);
    return () => reportarCarga(id, false);
  }, [id, loading, reportarCarga]);

  useEffect(() => {
    let active = true;
    setLoading(Boolean(path));
    setError('');
    setStatus(null);
    setResult(null);
    if (!path) return undefined;
    consultarIot(path)
      .then((data) => { if (active) setResult(data); })
      .catch((err) => {
        if (active) {
          setError(err.message);
          setStatus(err.status);
        }
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [path, revision]);

  return {
    result,
    error,
    status,
    loading,
    reload: () => setRevision((n) => n + 1),
  };
}
