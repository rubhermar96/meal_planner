import { useContext } from 'react';
import { SemanaContext } from '../context/semana-context';

export const useSemana = () => useContext(SemanaContext);
