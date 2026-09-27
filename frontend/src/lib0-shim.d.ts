// Minimal ambient declarations for lib0's binary codec (a transitive dep
// via y-protocols with no shipped types). Covers exactly the surface
// collab-ws.ts uses — nothing more.
declare module "lib0/encoding" {
  export interface Encoder {
    cpos: number;
    cbuf: Uint8Array;
    bufs: Uint8Array[][];
  }
  export function createEncoder(): Encoder;
  export function toUint8Array(encoder: Encoder): Uint8Array;
  export function writeVarUint(encoder: Encoder, num: number): void;
  export function writeVarUint8Array(encoder: Encoder, arr: Uint8Array): void;
  export function length(encoder: Encoder): number;
}

declare module "lib0/decoding" {
  export interface Decoder {
    arr: Uint8Array;
    pos: number;
  }
  export function createDecoder(arr: Uint8Array): Decoder;
  export function readVarUint(decoder: Decoder): number;
  export function readVarUint8Array(decoder: Decoder): Uint8Array;
}
