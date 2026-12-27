package app.adam.companion

import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyPairGenerator
import java.security.KeyStore
import java.security.PrivateKey
import java.security.Signature
import java.security.spec.ECGenParameterSpec

/** This phone's identity. The private key never leaves the Android Keystore. */
object DeviceKey {
    private const val ALIAS = "laptop-link"
    private fun store() = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }

    private fun ensure() {
        if (store().containsAlias(ALIAS)) return
        KeyPairGenerator.getInstance(KeyProperties.KEY_ALGORITHM_EC, "AndroidKeyStore").apply {
            initialize(
                KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_SIGN)
                    .setAlgorithmParameterSpec(ECGenParameterSpec("secp256r1"))
                    .setDigests(KeyProperties.DIGEST_SHA256)
                    .build())
        }.generateKeyPair()
    }

    private fun base64(bytes: ByteArray) = Base64.encodeToString(bytes, Base64.NO_WRAP)

    fun publicKey(): String {
        ensure()
        return base64(store().getCertificate(ALIAS).publicKey.encoded)
    }

    fun sign(challenge: String): String {
        ensure()
        val signature = Signature.getInstance("SHA256withECDSA")
        signature.initSign(store().getKey(ALIAS, null) as PrivateKey)
        signature.update(challenge.toByteArray())
        return base64(signature.sign())
    }
}
