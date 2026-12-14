import { createContext, useContext } from "react";

export type Tone = "success" | "error" | "info";
type Notify = (message: string, tone?: Tone, destination?: string) => void;

export const NotifyContext = createContext<Notify>(() => {});
export const useNotify = () => useContext(NotifyContext);
