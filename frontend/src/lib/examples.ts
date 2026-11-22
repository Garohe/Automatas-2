export interface Example {
  name: string;
  source: string;
}

export const EXAMPLES: Example[] = [
  {
    name: "Operaciones básicas",
    source: `# Operaciones básicas sobre las cuentas precargadas
DEPOSITAR cuenta1 500
TRANSFERIR cuenta1 A cuenta2 100
CONSULTAR cuenta2
SI cuenta1 > 1000 ENTONCES NOTIFICAR "Saldo alto en cuenta1"
LISTAR CUENTAS
`,
  },
  {
    name: "Optimización: fusión de fondos",
    source: `# Los depósitos y retiros consecutivos sobre la misma cuenta se fusionan
DEPOSITAR cuenta1 100
DEPOSITAR cuenta1 250
DEPOSITAR cuenta1 50
RETIRAR cuenta2 300
RETIRAR cuenta2 200
CONSULTAR cuenta1
CONSULTAR cuenta1
`,
  },
  {
    name: "Optimización: código muerto",
    source: `# cuenta1 es de AHORRO (sobregiro 0): su saldo nunca es negativo
SI cuenta1 < 0 ENTONCES NOTIFICAR "Esto nunca se ejecuta"
SI cuenta1 >= 0 ENTONCES NOTIFICAR "Esto siempre se ejecuta"
# cuenta2 es CORRIENTE (sobregiro 1000): aquí no se puede decidir
SI cuenta2 < 0 ENTONCES NOTIFICAR "cuenta2 en sobregiro"
`,
  },
  {
    name: "Rollback en ejecución",
    source: `# El retiro está dentro de un SI: la semántica solo advierte,
# la VM detecta los fondos insuficientes y revierte TODO el programa
DEPOSITAR cuenta2 1000
NOTIFICAR "Este aviso no saldrá"
SI cuenta1 > 100 ENTONCES RETIRAR cuenta1 999999
`,
  },
  {
    name: "Correo y bloqueo",
    source: `BLOQUEAR cuenta2
ACTIVAR cuenta4
DEPOSITAR cuenta4 200
ENVIAR CORREO A "carlos.ruiz@example.com" MENSAJE "Su cuenta fue reactivada"
`,
  },
  {
    name: "Errores léxicos",
    source: `DEPOSITAR cuenta1@ 500
RETIRAR 1cuenta 20
SI cuenta1 = 12. ENTONCES LISTAR CUENTAS
NOTIFICAR "cadena sin cerrar
`,
  },
  {
    name: "Errores sintácticos",
    source: `DEPOSITAR cuenta1
TRANSFERIR cuenta1 cuenta2 100
SI cuenta1 > 5 ENTONCES SI cuenta2 > 1 ENTONCES LISTAR CUENTAS
depositar cuenta1 10
LISTAR CUENTAS CONSULTAR cuenta1
`,
  },
  {
    name: "Errores semánticos",
    source: `DEPOSITAR cuenta9 100
RETIRAR cuenta1 6000
RETIRAR cuenta3 50
TRANSFERIR cuenta1 A cuenta1 10
DEPOSITAR cuenta4 10
ENVIAR CORREO A "no-es-un-correo" MENSAJE "hola"
`,
  },
];
