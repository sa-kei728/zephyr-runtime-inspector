#ifndef ZRI_JSON_H
#define ZRI_JSON_H

#include <ctype.h>

/* Returns the character, or '?' when it cannot be in a JSON string as it is. */
static inline char zri_json_char(char c)
{
	return isprint((unsigned char)c) && c != '"' && c != '\\' ? c : '?';
}

#endif
