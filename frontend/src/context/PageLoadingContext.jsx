import { createContext, useCallback, useContext, useState } from 'react';
import { Cargando } from '../components/catalogo/CatalogoUI';

const PageLoadingContext = createContext(null);

export function PageLoadingProvider({ children }) {
  const [pendientes, setPendientes] = useState(() => new Set());
  const reportarCarga = useCallback((id, cargando) => {
    setPendientes(actuales => {
      if (actuales.has(id) === cargando) return actuales;
      const siguientes = new Set(actuales);
      if (cargando) siguientes.add(id);
      else siguientes.delete(id);
      return siguientes;
    });
  }, []);
  const cargando = pendientes.size > 0;

  return <PageLoadingContext.Provider value={reportarCarga}>
    {cargando && <div className="zaas-page-loading"><Cargando /></div>}
    <div hidden={cargando} aria-busy={cargando}>{children}</div>
  </PageLoadingContext.Provider>;
}

export function usePageLoading() {
  return useContext(PageLoadingContext);
}
