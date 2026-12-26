<?php

declare(strict_types=1);

namespace OCA\SheetMusicRestorer\Migration;

use Closure;
use OCP\DB\ISchemaWrapper;
use OCP\DB\Types;
use OCP\Migration\IOutput;
use OCP\Migration\SimpleMigrationStep;

/** Merkt, welche Tag-Zuordnungen die App gesetzt hat. status: 1 selbst gesetzt, 2 schon vorhanden, 0 von Hand entfernt */
class Version1000Date20261223000000 extends SimpleMigrationStep {
	public function changeSchema(IOutput $output, Closure $schemaClosure, array $options): ?ISchemaWrapper {
		$schema = $schemaClosure();
		if ($schema->hasTable('smr_tags')) {
			return null;
		}
		$t = $schema->createTable('smr_tags');
		$t->addColumn('id', Types::BIGINT, ['autoincrement' => true, 'notnull' => true]);
		$t->addColumn('fileid', Types::BIGINT, ['notnull' => true]);
		$t->addColumn('name', Types::STRING, ['notnull' => true, 'length' => 64]);
		$t->addColumn('tagid', Types::BIGINT, ['notnull' => true]);
		$t->addColumn('status', Types::SMALLINT, ['notnull' => true]);
		$t->setPrimaryKey(['id']);
		$t->addUniqueIndex(['fileid', 'name'], 'smr_tag_uq');
		return $schema;
	}
}
