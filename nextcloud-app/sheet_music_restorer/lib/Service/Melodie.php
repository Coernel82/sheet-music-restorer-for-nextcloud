<?php

declare(strict_types=1);

namespace OCA\SheetMusicRestorer\Service;

/** Portierung von toene, namen, tonart und _abstand aus sheet_music_restorer/suche.py. */
final class Melodie {
	/** längste durchsuchbare Melodie */
	public const MAX = 60;
	private const TON = ['c' => 0, 'd' => 2, 'e' => 4, 'f' => 5, 'g' => 7, 'a' => 9, 'h' => 11, 'b' => 10];
	private const NAME = ['C', 'Cis', 'D', 'Es', 'E', 'F', 'Fis', 'G', 'As', 'A', 'B', 'H'];
	private const DUR = [-7 => 'Ces', 'Ges', 'Des', 'As', 'Es', 'B', 'F', 'C', 'G', 'D', 'A', 'E', 'H', 'Fis', 'Cis'];
	private const MOLL = [-7 => 'as', 'es', 'b', 'f', 'c', 'g', 'd', 'a', 'e', 'h', 'fis', 'cis', 'gis', 'dis', 'ais'];
	private const VORZEICHEN = ['' => 0, 'is' => 1, '#' => 1, 'es' => -1, 's' => -1, 'b' => -1, 'isis' => 2, 'eses' => -2];

	/** @return list<int> Tonklassen; deutsch: b = B, h = H */
	public static function toene(string $text, ?\Closure $l = null): array {
		$text = str_replace(['♯', '♭'], ['#', 'b'], mb_strtolower(trim($text)));
		$r = [];
		foreach (preg_split('/[\s,;|\-–]+/u', $text, -1, PREG_SPLIT_NO_EMPTY) ?: [] as $wort) {
			$ohne = (string)preg_replace('/[\'’\d]+$/u', '', $wort);
			if (preg_match('/^([a-h])(isis|eses|is|es|s|#|b)?$/D', $ohne, $m) !== 1
				|| (($m[2] ?? '') === 's' && $m[1] !== 'e' && $m[1] !== 'a')) {
				throw new \InvalidArgumentException(self::t($l, '“%s” is not a note. Example: g g a g c b', $wort));
			}
			$r[] = (self::TON[$m[1]] + self::VORZEICHEN[$m[2] ?? ''] + 12) % 12;
		}
		return $r;
	}

	private static function t(?\Closure $l, string $text, string $wort): string {
		return $l ? $l($text, [$wort]) : sprintf($text, $wort);
	}

	/** Folge als Zeichenkette: je Schritt (oder Ton) ein Zeichen. @param list<int|string> $toene */
	public static function folge(array $toene, bool $tonartEgal): string {
		$s = '';
		if ($tonartEgal) {
			for ($i = 1, $n = count($toene); $i < $n; $i++) {
				$s .= chr(65 + (((int)$toene[$i] - (int)$toene[$i - 1]) % 12 + 12) % 12);
			}
		} else {
			foreach ($toene as $t) {
				$s .= chr(65 + (int)$t % 12);
			}
		}
		return $s;
	}

	/**
	 * Kleinste Zahl von Lesefehlern, mit der das Muster irgendwo in der Folge vorkommt, und die erste Stelle,
	 * an der sie erreicht wird. Gleiche Werte wie _abstand im Original, aber bitparallel nach Myers.
	 * Muster höchstens MAX Zeichen (eine 64-Bit-Zahl).
	 * @param array<string,int> $bits aus bits()
	 * @return array{int,int}|null [Fehler, Ende]; null, wenn mehr als $erlaubt
	 */
	public static function abstand(string $muster, array $bits, string $folge, int $erlaubt): ?array {
		$m = strlen($muster);
		$genau = strpos($folge, $muster);
		if ($genau !== false) {
			return [0, $genau + $m];
		}
		if ($erlaubt === 0) {
			return null;
		}
		$alle = (1 << $m) - 1;
		$oben = 1 << ($m - 1);
		$pv = $alle;
		$mv = 0;
		$wert = $best = $m;
		$ende = 0;
		for ($j = 0, $n = strlen($folge); $j < $n; $j++) {
			$eq = $bits[$folge[$j]] ?? 0;
			$xh = (((($eq & $pv) + $pv) & $alle) ^ $pv) | $eq;
			$ph = $mv | ($alle & ~($xh | $pv));
			$mh = $pv & $xh;
			if ($ph & $oben) {
				$wert++;
			} elseif ($mh & $oben) {
				if (--$wert < $best) {
					$best = $wert;
					$ende = $j + 1;
				}
			}
			$ph = ($ph << 1) & $alle;
			$xv = $eq | $mv;
			$pv = (($mh << 1) & $alle) | ($alle & ~($xv | $ph));
			$mv = $ph & $xv;
		}
		return $best <= $erlaubt ? [$best, $ende] : null;
	}

	/** @return array<string,int> je Zeichen die Stellen im Muster als Bits */
	public static function bits(string $muster): array {
		$bits = [];
		for ($i = 0, $m = strlen($muster); $i < $m; $i++) {
			$bits[$muster[$i]] = ($bits[$muster[$i]] ?? 0) | (1 << $i);
		}
		return $bits;
	}

	public static function namen(string $midi, int $n = 12): string {
		$t = preg_split('/\s+/', $midi, -1, PREG_SPLIT_NO_EMPTY) ?: [];
		return implode(' ', array_map(static fn ($x) => self::NAME[(int)$x % 12], array_slice($t, 0, $n)));
	}

	public static function tonart(int|string|null $v): ?string {
		if ($v === null) {
			return null;
		}
		return (self::DUR[(int)$v] ?? '?') . '-Dur / ' . (self::MOLL[(int)$v] ?? '?') . '-Moll';
	}
}
