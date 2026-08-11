import { useCallback, useState, useEffect } from 'react';
import api, { listaDe } from '../../../api/axios';
import { useAuth } from '../../auth/hooks/useAuth';
import { useToast } from '../../../hooks/useToast';
import { mensajeDeError } from '../../../utils/errores';
import {
    UserGroupIcon,
    PlusIcon,
    CheckCircleIcon,
    SparklesIcon,
    PaperAirplaneIcon,
    EnvelopeIcon,
    XMarkIcon,
    ArrowRightOnRectangleIcon
} from '@heroicons/react/24/outline';

// --- SUB-COMPONENTE: Tarjeta de Grupo Individual ---
const GroupCard = ({ group, isActive, usuarioActual, onSelect, onInvite, onLeave, onRemoveMember }) => {
    const [inviteInput, setInviteInput] = useState("");

    const handleInviteSubmit = (e) => {
        e.preventDefault();
        if (!inviteInput.trim()) return;
        onInvite(group.id, inviteInput);
        setInviteInput("");
    };

    const miembros = group.members_detail ?? [];
    const maxVisible = 4;
    const visibleMembers = miembros.slice(0, maxVisible);
    const remainingCount = miembros.length - maxVisible;

    return (
        <div className={`card flex flex-col h-full transition-all duration-300 ${isActive
                ? 'ring-2 ring-[color:hsl(var(--primary))] shadow-lg bg-[color:hsl(var(--card))]'
                : 'hover:shadow-md hover:border-[color:hsl(var(--primary))]/30'
            }`}>
            {/* Cabecera */}
            <div className="p-5 pb-0">
                <div className="flex justify-between items-start gap-4">
                    <div className="p-2.5 rounded-xl bg-[color:hsl(var(--secondary))]/20 text-[color:hsl(var(--secondary-foreground))] shrink-0">
                        <UserGroupIcon className="w-6 h-6" />
                    </div>

                    {isActive ? (
                        <span className="px-2 py-1 bg-green-100 dark:bg-green-950/60 text-green-700 dark:text-green-300 text-[10px] font-bold uppercase tracking-wider rounded-md border border-green-200 dark:border-green-900">
                            Activo
                        </span>
                    ) : (
                        <button
                            onClick={() => onSelect(group)}
                            className="px-3 py-1.5 text-xs font-bold text-[color:hsl(var(--primary))] border border-[color:hsl(var(--primary))]/30 rounded-lg hover:bg-[color:hsl(var(--primary))] hover:text-white transition-colors"
                        >
                            Seleccionar
                        </button>
                    )}
                </div>

                <h3 className="text-lg font-bold text-[color:hsl(var(--foreground))] mt-4 mb-1 truncate">
                    {group.name}
                </h3>
            </div>

            {/* Cuerpo: Miembros */}
            <div className="px-5 py-4 flex-1">
                <p className="text-[10px] font-bold text-[color:hsl(var(--muted-foreground))] uppercase tracking-wider mb-2">
                    Miembros
                </p>
                <div className="flex flex-wrap items-center gap-2 py-1">
                    {visibleMembers.map((member) => {
                        const soyYo = member.username === usuarioActual;
                        return (
                            <span
                                key={member.id}
                                className="group/miembro inline-flex items-center gap-1.5 pl-1 pr-2 py-1 rounded-full bg-[color:hsl(var(--muted))] text-xs font-medium text-[color:hsl(var(--foreground))]"
                                title={member.username}
                            >
                                <span className="inline-flex items-center justify-center w-6 h-6 rounded-full bg-[color:hsl(var(--secondary))] text-[10px] font-bold text-[color:hsl(var(--secondary-foreground))] uppercase">
                                    {member.username.charAt(0)}
                                </span>
                                {soyYo ? 'Tú' : member.username}
                                {!soyYo && (
                                    <button
                                        type="button"
                                        onClick={() => onRemoveMember(group, member)}
                                        className="opacity-0 group-hover/miembro:opacity-100 transition-opacity text-[color:hsl(var(--muted-foreground))] hover:text-red-500 cursor-pointer"
                                        title={`Quitar a ${member.username} del grupo`}
                                    >
                                        <XMarkIcon className="w-3.5 h-3.5" />
                                    </button>
                                )}
                            </span>
                        );
                    })}
                    {remainingCount > 0 && (
                        <span className="text-xs font-medium text-[color:hsl(var(--muted-foreground))]">
                            +{remainingCount} más
                        </span>
                    )}
                </div>
            </div>

            {/* Pie: Input */}
            <div className="p-4 bg-[color:hsl(var(--muted))]/30 border-t border-[color:hsl(var(--border))] mt-auto rounded-b-xl">
                <form onSubmit={handleInviteSubmit} className="flex gap-2">
                    <input
                        type="text"
                        value={inviteInput}
                        onChange={(e) => setInviteInput(e.target.value)}
                        placeholder="Invitar usuario..."
                        className="flex-1 min-w-0 bg-[color:hsl(var(--background))] border border-[color:hsl(var(--border))] rounded-lg px-3 py-1.5 text-sm focus:outline-none focus:border-[color:hsl(var(--primary))]"
                    />
                    <button
                        type="submit"
                        disabled={!inviteInput}
                        className="p-2 bg-[color:hsl(var(--primary))] text-white rounded-lg hover:opacity-90 disabled:opacity-50 transition-opacity cursor-pointer"
                        title="Enviar invitación"
                    >
                        <PaperAirplaneIcon className="w-4 h-4" />
                    </button>
                </form>

                <button
                    type="button"
                    onClick={() => onLeave(group)}
                    className="mt-3 w-full text-xs font-medium text-[color:hsl(var(--muted-foreground))] hover:text-red-500 transition-colors flex items-center justify-center gap-1.5 cursor-pointer"
                >
                    <ArrowRightOnRectangleIcon className="w-4 h-4" /> Salir del grupo
                </button>
            </div>
        </div>
    );
};

// --- COMPONENTE PRINCIPAL ---
export const GroupsPage = () => {
    const { user, selectGroup, activeGroup } = useAuth();
    const toast = useToast();
    const [groups, setGroups] = useState([]);
    const [invitaciones, setInvitaciones] = useState([]);
    const [newGroupName, setNewGroupName] = useState('');
    const [loading, setLoading] = useState(true);

    const cargarTodo = useCallback(async () => {
        try {
            const [resGrupos, resInvitaciones] = await Promise.all([
                api.get('groups/'),
                api.get('invitations/'),
            ]);
            const grupos = listaDe(resGrupos);
            setGroups(grupos);
            setInvitaciones(listaDe(resInvitaciones));

            // El grupo activo vive en localStorage, así que puede apuntar a uno
            // que ya no existe o del que hemos salido. Se reconcilia con lo que
            // dice el servidor en vez de mostrar un grupo fantasma.
            const activoSigueSiendoValido = grupos.some(g => g.id === activeGroup?.id);
            if (!activoSigueSiendoValido) {
                selectGroup(grupos[0] ?? null);
            }
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se pudieron cargar tus grupos'));
        } finally {
            setLoading(false);
        }
        // activeGroup/selectGroup solo se usan para elegir uno por defecto la
        // primera vez; incluirlos recargaría la página a cada cambio de grupo.
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    useEffect(() => {
        cargarTodo();
    }, [cargarTodo]);

    const createGroup = async (e) => {
        e.preventDefault();
        if (!newGroupName.trim()) return;
        try {
            const res = await api.post('groups/', { name: newGroupName });
            setGroups([...groups, res.data]);
            selectGroup(res.data);
            setNewGroupName('');
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se pudo crear el grupo'));
        }
    };

    const handleInvite = async (groupId, username) => {
        try {
            // Ahora crea una invitación pendiente: la persona decide si entra.
            const res = await api.post(`groups/${groupId}/invite/`, { username });
            toast.exito(res.data.status);
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se pudo enviar la invitación'));
        }
    };

    const responderInvitacion = async (invitacion, respuesta) => {
        try {
            await api.post(`invitations/${invitacion.id}/${respuesta}/`);
            setInvitaciones(previas => previas.filter(i => i.id !== invitacion.id));
            if (respuesta === 'accept') cargarTodo();
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se pudo responder a la invitación'));
        }
    };

    const salirDelGrupo = async (group) => {
        if (!confirm(`¿Seguro que quieres salir de "${group.name}"?`)) return;
        try {
            const res = await api.post(`groups/${group.id}/leave/`);
            toast.exito(res.data.status);
            if (activeGroup?.id === group.id) selectGroup(null);
            cargarTodo();
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se pudo salir del grupo'));
        }
    };

    const quitarMiembro = async (group, member) => {
        if (!confirm(`¿Quitar a ${member.username} de "${group.name}"?`)) return;
        try {
            await api.post(`groups/${group.id}/remove_member/`, { user_id: member.id });
            cargarTodo();
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se pudo quitar al miembro'));
        }
    };

    if (loading) return (
        <div className="min-h-[60vh] flex flex-col items-center justify-center text-[color:hsl(var(--muted-foreground))] animate-pulse">
            <UserGroupIcon className="w-10 h-10 mb-4 text-[color:hsl(var(--primary))]" />
            <p>Cargando tus grupos...</p>
        </div>
    );

    return (
        <div className="max-w-6xl mx-auto py-8 font-sans animate-fade-in space-y-10 px-4">

            {/* CABECERA */}
            <div>
                <h1 className="text-3xl font-bold text-[color:hsl(var(--foreground))] tracking-tight">Mis Grupos</h1>
                <p className="text-[color:hsl(var(--muted-foreground))] mt-1">
                    Gestiona los espacios donde compartes tus recetas y planificaciones.
                </p>
            </div>

            {/* INVITACIONES PENDIENTES */}
            {invitaciones.length > 0 && (
                <div className="space-y-3">
                    {invitaciones.map(inv => (
                        <div
                            key={inv.id}
                            className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-4 rounded-xl border border-[color:hsl(var(--primary))]/30 bg-[color:hsl(var(--primary))]/5"
                        >
                            <div className="flex items-center gap-3">
                                <EnvelopeIcon className="w-6 h-6 text-[color:hsl(var(--primary))] shrink-0" />
                                <p className="text-sm text-[color:hsl(var(--foreground))]">
                                    <span className="font-bold">{inv.invited_by_name}</span> te ha invitado a{' '}
                                    <span className="font-bold">{inv.group_name}</span>
                                </p>
                            </div>
                            <div className="flex gap-2 shrink-0">
                                <button
                                    onClick={() => responderInvitacion(inv, 'accept')}
                                    className="btn-primary px-4 py-1.5 text-sm cursor-pointer"
                                >
                                    Aceptar
                                </button>
                                <button
                                    onClick={() => responderInvitacion(inv, 'reject')}
                                    className="px-4 py-1.5 text-sm font-bold text-[color:hsl(var(--muted-foreground))] hover:text-[color:hsl(var(--foreground))] transition-colors cursor-pointer"
                                >
                                    Rechazar
                                </button>
                            </div>
                        </div>
                    ))}
                </div>
            )}

            {/* PANEL GRUPO ACTIVO */}
            <div className="rounded-2xl bg-gradient-to-br from-[color:hsl(var(--primary))] to-[color:hsl(var(--primary))]/80 text-white p-6 md:p-10 shadow-xl relative overflow-hidden">
                <div className="absolute top-0 right-0 -mt-10 -mr-10 w-64 h-64 bg-white/10 rounded-full blur-3xl pointer-events-none"></div>

                <div className="relative z-10 flex flex-col md:flex-row items-start md:items-center justify-between gap-6">
                    <div>
                        <div className="flex items-center gap-2 font-bold text-xs uppercase tracking-widest mb-3 opacity-90">
                            <SparklesIcon className="w-4 h-4" /> Cocinando ahora en
                        </div>
                        <h2 className="text-3xl md:text-5xl font-extrabold mb-2 tracking-tight">
                            {activeGroup?.name || 'Ninguno'}
                        </h2>
                        <p className="text-sm opacity-90 max-w-lg">
                            Todas las recetas que crees y las comidas que planifiques se asignarán a este grupo automáticamente.
                        </p>
                    </div>

                    <div className="shrink-0 bg-white/20 backdrop-blur-md px-4 py-2 rounded-lg border border-white/30 flex items-center gap-2">
                        <CheckCircleIcon className="w-5 h-5" />
                        <span className="font-bold text-sm">Grupo Activo</span>
                    </div>
                </div>
            </div>

            {/* GRID */}
            <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6">

                {/* 1. TARJETA CREAR */}
                <div className="rounded-xl border-2 border-dashed border-[color:hsl(var(--border))] bg-[color:hsl(var(--background))] hover:border-[color:hsl(var(--primary))] hover:bg-[color:hsl(var(--primary))]/5 transition-all p-6 flex flex-col items-center justify-center text-center h-full min-h-[280px]">
                    <div className="w-14 h-14 rounded-full bg-[color:hsl(var(--muted))] flex items-center justify-center mb-4 shadow-sm">
                        <PlusIcon className="w-7 h-7 text-[color:hsl(var(--primary))]" />
                    </div>
                    <h3 className="font-bold text-[color:hsl(var(--foreground))] text-lg mb-2">Nuevo Grupo</h3>

                    <form onSubmit={createGroup} className="w-full max-w-[220px] mt-2">
                        <input
                            type="text"
                            placeholder="Nombre del grupo..."
                            value={newGroupName}
                            onChange={e => setNewGroupName(e.target.value)}
                            className="w-full text-center text-sm bg-transparent border-b border-[color:hsl(var(--border))] focus:border-[color:hsl(var(--primary))] outline-none py-2 mb-4 transition-colors placeholder:text-[color:hsl(var(--muted-foreground))]"
                        />
                        {/* CAMBIO AQUÍ: Botón con btn-primary (Berry) */}
                        <button
                            type="submit"
                            disabled={!newGroupName.trim()}
                            className="w-full btn-primary py-2 px-4 shadow-md shadow-pink-500/20 disabled:opacity-50 disabled:shadow-none"
                        >
                            Crear Grupo
                        </button>
                    </form>
                </div>

                {/* 2. TARJETAS GRUPOS */}
                {groups.map(group => (
                    <GroupCard
                        key={group.id}
                        group={group}
                        isActive={activeGroup?.id === group.id}
                        usuarioActual={user?.username}
                        onSelect={selectGroup}
                        onInvite={handleInvite}
                        onLeave={salirDelGrupo}
                        onRemoveMember={quitarMiembro}
                    />
                ))}
            </div>
        </div>
    );
};
