export function isSimulator(board: string): boolean {
  return /^(native_sim|qemu_)/.test(board);
}
